// The worker owns Player. Emote alone promotes the back buffer to the front.
#if DESKBOT_EFC_HAPPY_TRIAL
#include "studio_efc_happy.inc"
#endif
class FaceRaster {
public:
    static constexpr int Side = deskbot_face::kSide;
    static constexpr size_t Pixels = Side * Side;
#if DESKBOT_EFC_HAPPY_TRIAL
    // The S3 ROM zlib decoder needs scratch on the worker's PSRAM stack.
    static constexpr uint32_t WorkerStackBytes = 32 * 1024;
#elif DESKBOT_PROCEDURAL_FACE
    static constexpr uint32_t WorkerStackBytes = 8192;
#else
    static constexpr uint32_t WorkerStackBytes = 6144;
#endif
    struct Frame {
        ActiveFacePose pose{};
        deskbot_face::Phase phase{};
        uint32_t clock = 0, advance_us = 0, compose_us = 0;
        bool valid = false;
#if DESKBOT_FRAME_TIMING
        int64_t ready_us = 0, worker_due_us = 0, worker_start_us = 0, draw_start_us = 0;
        uint32_t id = 0, stack_free_bytes = 0;
        uint64_t voice_gaze_sample = 0;
#endif
    };

#if DESKBOT_PROCEDURAL_FACE && defined(DESKBOT_IS_VAMPIRE) && !DESKBOT_EFC_HAPPY_TRIAL
    // The compositor owns the current front until Promote releases it.
    deskbot_face::CharacterInk FrontInk() const { return ink_[front_]; }
#endif

    bool Start(ActiveFace& player
#if DESKBOT_EFC_HAPPY_TRIAL
               , bool matching_pack, unsigned happy_body_frames, int happy_index
#endif
    ) {
        player_ = &player;
#if DESKBOT_PROCEDURAL_FACE
        const esp_timer_create_args_t wake_timer_args = {
            .callback = &FaceRaster::Wake,
            .arg = this,
            .dispatch_method = ESP_TIMER_TASK,
            .name = "deskbot_face",
        };
        esp_timer_create(&wake_timer_args, &wake_timer_);
#endif
#if DESKBOT_EFC_HAPPY_TRIAL
        if (matching_pack) {
            efc_.Configure(happy_body_frames, happy_index);
            player.UseSampledBody(unsigned(happy_index));
        }
#endif
        for (auto& buffer : pixels_) {
            buffer = static_cast<uint16_t*>(heap_caps_malloc(Pixels * sizeof(uint16_t),
                                                             MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
        }
        done_ = xSemaphoreCreateBinary();
        if (pixels_[0] && pixels_[1] && done_ &&
#if DESKBOT_PROCEDURAL_FACE && defined(DESKBOT_IS_VAMPIRE) && !DESKBOT_EFC_HAPPY_TRIAL
            DrawInitial(player) &&
#else
            player.Draw(0, 0, Side, Side, pixels_[0], Side, true) &&
#endif
            xTaskCreatePinnedToCoreWithCaps(Entry, "deskbot_face", WorkerStackBytes, this, 3, &task_, 1,
                                           MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT) == pdPASS) {
            frames_[0] = {player.CurrentPose(), player.GetPhase(), player.Clock(), 0, 0, true};
            ESP_LOGI("LayeredFace", "background raster ready pixels=%u", unsigned(Pixels * 2));
            return true;
        }
        Stop();
        return false;
    }

    bool Running() const { return task_ != nullptr; }
    void Stop() {
        if (task_) {
            portENTER_CRITICAL(&lock_);
            stopping_ = true;
            portEXIT_CRITICAL(&lock_);
            xTaskNotifyGive(task_);
            xSemaphoreTake(done_, portMAX_DELAY);
            vTaskDeleteWithCaps(task_);
            task_ = nullptr;
        }
#if DESKBOT_PROCEDURAL_FACE
        if (wake_timer_) {
            esp_timer_delete(wake_timer_);
            wake_timer_ = nullptr;
        }
        voice_mouth_.Reset();
#endif
        if (done_) { vSemaphoreDelete(done_); done_ = nullptr; }
#if DESKBOT_EFC_HAPPY_TRIAL
        efc_.Close();
#endif
        for (auto& buffer : pixels_) {
            heap_caps_free(buffer);
            buffer = nullptr;
        }
    }

    void Activate(bool active) {
        portENTER_CRITICAL(&lock_);
        const bool changed = request_.active != active;
        if (changed) {
            request_.active = active;
            ++request_.activation;
            ready_ = false;
            if (!active) {
                ReleaseGaze();
                ClearVoiceGaze();
            }
        }
        portEXIT_CRITICAL(&lock_);
        if (changed) xTaskNotifyGive(task_);
    }

    void Request(const char* name, int index, bool replay, bool cancel = false) {
        portENTER_CRITICAL(&lock_);
        const bool changed = replay || index != request_.index;
        if (changed) {
            std::strcpy(request_.semantic, name);
            request_.index = index;
            request_.replay = replay;
            request_.cancel = cancel;
            // Let the one pending frame reach the front before retargeting.
            // The worker then starts from the same pose the display consumed.
            ++request_.cue;
        }
        portEXIT_CRITICAL(&lock_);
        if (changed) xTaskNotifyGive(task_);
    }

    bool Promote(
#if DESKBOT_FRAME_TIMING
        int64_t& promoted_us
#endif
    ) {
        portENTER_CRITICAL(&lock_);
        const bool ready = ready_;
        if (ready) {
            front_ ^= 1;
            ready_ = false;
#if DESKBOT_FRAME_TIMING
            promoted_us = esp_timer_get_time();
            slot_released_us_ = promoted_us;
#endif
        }
        portEXIT_CRITICAL(&lock_);
        if (ready) xTaskNotifyGive(task_);
        return ready;
    }

    const Frame& Front() const { return frames_[front_]; }

    bool Copy(int x, int y, int width, int height, uint16_t* out, int stride, bool swap) const {
        if (!Front().valid || !out || x < 0 || y < 0 || width <= 0 || height <= 0 ||
            width > Side-x || height > Side-y || stride < width) return false;
        const uint16_t* src = pixels_[front_] + y * Side + x;
        for (int row = 0; row < height; ++row) {
            if (swap) std::memcpy(out, src, width * sizeof(uint16_t));
            else for (int col = 0; col < width; ++col) out[col] = __builtin_bswap16(src[col]);
            src += Side;
            out += stride;
        }
        return true;
    }

private:
    struct RequestState {
        char semantic[32]{};
        uint32_t cue = 0, activation = 0;
        int index = -1;
        bool active = false, replay = false, cancel = false;
    };
    static void Entry(void* context) {
        auto& self = *static_cast<FaceRaster*>(context);
        self.Run();
#if DESKBOT_PROCEDURAL_FACE
        if (self.wake_timer_ && esp_timer_stop(self.wake_timer_) != ESP_OK) {
            // An expired timer can still be delivering its callback on the other core.
            while (self.wake_pending_.load(std::memory_order_acquire)) vTaskDelay(1);
        }
#endif
        xSemaphoreGive(self.done_);
        vTaskSuspend(nullptr);
    }

#if DESKBOT_PROCEDURAL_FACE
    static void Wake(void* context) {
        auto& self = *static_cast<FaceRaster*>(context);
        xTaskNotifyGive(self.task_);
        self.wake_pending_.store(false, std::memory_order_release);
    }

    bool ArmWake(uint64_t delay_us) {
        // A cue can wake the worker while an earlier deadline is still armed.
        if (!wake_timer_ || wake_pending_.load(std::memory_order_acquire)) return false;
        wake_pending_.store(true, std::memory_order_release);
        if (esp_timer_start_once(wake_timer_, delay_us) == ESP_OK) return true;
        wake_pending_.store(false, std::memory_order_release);
        return false;
    }
#endif

    void Run() {
        uint32_t cue = 0, activation = 0;
        int64_t pose_time = 0, next_frame = 0;
        deskbot_face::LiveGaze gaze;
        int64_t gaze_time = 0, last_touch_us = 0;
#if DESKBOT_FRAME_TIMING
        uint32_t frame_id = 0, stack_free_bytes = 0;
        int64_t next_stack_sample_us = 0;
#endif
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
        uint32_t last_voice_point = 0;
#endif
        for (;;) {
            portENTER_CRITICAL(&lock_);
            const RequestState request = request_;
            const bool stopping = stopping_;
            const bool ready = ready_;
            const unsigned back = front_ ^ 1;
#if DESKBOT_FRAME_TIMING
            const int64_t slot_released_us = slot_released_us_;
#endif
            portEXIT_CRITICAL(&lock_);
            if (stopping) return;
            const int64_t now = esp_timer_get_time();
            const bool changed = cue != request.cue || activation != request.activation;
            if (!request.active || ready || (!changed && now < next_frame)) {
                TickType_t wait_ticks = portMAX_DELAY;
                if (request.active && !ready && !changed) {
                    const int64_t remaining_us = next_frame - esp_timer_get_time();
                    if (remaining_us <= 0) continue;
                    const uint32_t remaining_ms = uint32_t((remaining_us + 999) / 1000);
                    wait_ticks = std::max<TickType_t>(1, pdMS_TO_TICKS(remaining_ms));
#if DESKBOT_PROCEDURAL_FACE
                    if (ArmWake(uint64_t(remaining_us))) wait_ticks += 2;
#endif
                }
                ulTaskNotifyTake(pdTRUE, wait_ticks);
                continue;
            }
            if (activation != request.activation) {
                activation = request.activation;
                pose_time = now;
                gaze = {};
                gaze_time = now;
                last_touch_us = 0;
                player_->DiscardMotionSample();
                player_->SetGaze({});
#if DESKBOT_PROCEDURAL_FACE
                // Returning from a menu must not resume the last syllable.
                voice_mouth_.Reset();
                player_->SetSpeech(0, 0, 0);
#endif
            }
            if (cue != request.cue) {
                if (now - pose_time > int64_t(ActiveFace::kMaxMotionSampleMs) * 1000)
                    player_->DiscardMotionSample();
                cue = request.cue;
#if DESKBOT_EFC_HAPPY_TRIAL
                efc_.Close();
                if (!request.cancel && efc_.Matches(request.index)) efc_.Open();
#endif
                if (request.cancel) player_->Cancel();
                else player_->Request(request.semantic, request.replay);
                pose_time = now;
            }
            const auto elapsed = uint32_t(std::min<int64_t>((now - pose_time) / 1000, 60000));
#if DESKBOT_PROCEDURAL_FACE
            bool fresh_speech=false;
            const auto speech=ReadSpeechSamples(uint64_t(now)/1000,fresh_speech);
            voice_mouth_.Advance(speech,fresh_speech,elapsed);
            player_->SetSpeech(voice_mouth_.Weight(),voice_mouth_.Open(),voice_mouth_.Spread(),
                               voice_mouth_.Lead(),voice_mouth_.Trail());
#endif
            player_->Advance(elapsed);
            pose_time += int64_t(elapsed) * 1000;
            const auto gaze_elapsed = static_cast<uint32_t>(std::min<int64_t>((now - gaze_time) / 1000, 100));
            auto point = gaze_point.load(std::memory_order_relaxed);
            if (point) last_touch_us = now;
            uint32_t voice_point = 0;
            uint64_t voice_sample = 0;
            if (!point && player_->AcceptsGaze() &&
                Application::GetInstance().GetDeviceState() == kDeviceStateListening) {
                const uint64_t sample = voice_gaze.load(std::memory_order_relaxed);
                const auto sampled_us = int64_t(sample >> kGazePointBits);
                if (sampled_us > last_touch_us && now - last_touch_us >= deskbot_face::VoiceGaze::kTouchReleaseUs &&
                    sampled_us <= now && now - sampled_us < deskbot_face::VoiceGaze::kHoldUs) {
                    voice_point = uint32_t(sample) & kGazePointMask;
                    point = voice_point;
                    voice_sample = sample;
                }
            }
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
            if (voice_point != last_voice_point) {
                if (voice_point) ESP_LOGI("LayeredFace", "voice gaze %s",
                                         ((voice_point - 1) & 511u) < 180 ? "left" : "right");
                last_voice_point = voice_point;
            }
#endif
            const auto gaze_offset = gaze.Advance(point, gaze_elapsed, player_->AcceptsGaze());
            player_->SetGaze(gaze_offset);
            gaze_time = now;
            const int64_t draw_start = esp_timer_get_time();
#if DESKBOT_FRAME_TIMING
            deskbot_frame_trace_mark(TraceRaster, TraceDraw);
#endif
            auto& frame = frames_[back];
            deskbot_face::Region regions[3]{{0, 0, Side, Side}};
            const unsigned count = frame.valid ? player_->Damage(frame.pose, regions) : 1;
#if DESKBOT_PROCEDURAL_FACE && !DESKBOT_EFC_HAPPY_TRIAL
#if defined(DESKBOT_IS_VAMPIRE)
            // A zero-damage tick retains this buffer's last painted extent.
            player_->DrawRegions(regions, count, pixels_[back], Side, true, &ink_[back]);
#else
            player_->DrawRegions(regions, count, pixels_[back], Side, true);
#endif
#else
#if DESKBOT_EFC_HAPPY_TRIAL
            const bool efc = efc_.Decode(player_->GetPhase(), int(player_->Current()), player_->Clock());
#endif
            for (unsigned i = 0; i < count; ++i) {
                const auto& r = regions[i];
#if DESKBOT_EFC_HAPPY_TRIAL
                if (efc) {
                    efc_.Copy(r, pixels_[back]);
                    continue;
                }
#endif
                player_->Draw(r.x, r.y, r.w, r.h, pixels_[back] + r.y * Side + r.x, Side, true);
            }
#endif
            frame = {player_->CurrentPose(), player_->GetPhase(), player_->Clock(),
                     uint32_t(draw_start - now), uint32_t(esp_timer_get_time() - draw_start), true};
#if DESKBOT_FRAME_TIMING
            // A frame still easing back from the other side has yet to show this gaze.
            const bool voice_left = voice_point && ((voice_point - 1) & 511u) < 180;
            if (voice_sample && (voice_left ? gaze_offset.x <= -2.f : gaze_offset.x >= 2.f))
                frame.voice_gaze_sample = voice_sample;
            if (now >= next_stack_sample_us) {
                stack_free_bytes = uint32_t(uxTaskGetStackHighWaterMark(nullptr));
                next_stack_sample_us = now + 5000000;
            }
            // A new cue or activation can start independently of the periodic deadline.
            frame.worker_due_us = changed ? 0 : std::max(next_frame, slot_released_us);
            frame.worker_start_us = now;
            frame.draw_start_us = draw_start;
            frame.id = ++frame_id;
            frame.stack_free_bytes = stack_free_bytes;
#else
            (void)voice_sample;
#endif
            next_frame = now + 40000;
            portENTER_CRITICAL(&lock_);
            ready_ = !stopping_ && request.activation == request_.activation;
#if DESKBOT_FRAME_TIMING
            if (ready_) frame.ready_us = esp_timer_get_time();
#endif
            portEXIT_CRITICAL(&lock_);
#if DESKBOT_FRAME_TIMING
            deskbot_frame_trace_mark(TraceRaster, TraceDone);
#endif
        }
    }

    ActiveFace* player_ = nullptr;
#if DESKBOT_EFC_HAPPY_TRIAL
    EfcHappy efc_;
#endif
    uint16_t* pixels_[2]{};
    Frame frames_[2]{};
#if DESKBOT_PROCEDURAL_FACE && defined(DESKBOT_IS_VAMPIRE) && !DESKBOT_EFC_HAPPY_TRIAL
    deskbot_face::CharacterInk ink_[2]{};
    bool DrawInitial(ActiveFace& player) {
        constexpr deskbot_face::Region full{0,0,Side,Side};
        return player.DrawRegions(&full,1,pixels_[0],Side,true,&ink_[0]);
    }
#endif
    unsigned front_ = 0;
    portMUX_TYPE lock_ = portMUX_INITIALIZER_UNLOCKED;
    RequestState request_{};
    TaskHandle_t task_ = nullptr;
#if DESKBOT_PROCEDURAL_FACE
    esp_timer_handle_t wake_timer_ = nullptr;
    std::atomic<bool> wake_pending_{false};
    deskbot_face::VoiceMouthEnvelope voice_mouth_{};
#endif
    SemaphoreHandle_t done_ = nullptr;
    bool ready_ = false, stopping_ = false;
#if DESKBOT_FRAME_TIMING
    int64_t slot_released_us_ = 0;
#endif
};
