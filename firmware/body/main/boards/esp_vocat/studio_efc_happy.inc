// The worker owns this decoder and its full-frame prediction buffer.
class EfcHappy {
public:
    bool Matches(int semantic) const { return semantic == happy_index_; }

    void Configure(unsigned frames, int happy_index) {
        expected_frames_ = frames;
        happy_index_ = happy_index;
    }

    void Open() {
        const size_t bytes = reinterpret_cast<uintptr_t>(deskbot_happy_efc_end) -
                             reinterpret_cast<uintptr_t>(deskbot_happy_efc_start);
        esp_efc_dec_info_t info{};
        if (esp_efc_dec_open(deskbot_happy_efc_start, bytes, &decoder_) != ESP_EFC_OK ||
            esp_efc_dec_get_info(decoder_, &info) != ESP_EFC_OK ||
            info.width != Side || info.height != Side || info.tile_size != 4 ||
            info.frame_count != int(expected_frames_)) {
            ESP_LOGW("EfcHappy", "open failed; using layered happy");
            Close();
            return;
        }
        pixels_ = static_cast<uint16_t*>(
            heap_caps_malloc(Side * Side * sizeof(uint16_t), MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
        if (!pixels_) {
            ESP_LOGW("EfcHappy", "decoder frame unavailable; using layered happy");
            Close();
            return;
        }
        ESP_LOGI("EfcHappy", "ready body_frames=%d asset_bytes=%u",
                 info.frame_count, unsigned(bytes));
    }

    void Close() {
        if (samples_ != 0) {
            ESP_LOGI("EfcHappy", "decoded=%u mean_us=%u max_tick_us=%u stack_free_bytes=%u",
                     samples_, unsigned(decode_total_us_ / samples_), max_tick_us_, unsigned(uxTaskGetStackHighWaterMark(nullptr)));
        }
        samples_ = 0;
        decode_total_us_ = max_tick_us_ = 0;
        esp_efc_dec_close(decoder_);
        decoder_ = nullptr;
        heap_caps_free(pixels_);
        pixels_ = nullptr;
        decoded_ = -1;
    }

    bool Decode(deskbot_face::Phase phase, int semantic, uint32_t clock) {
        if (semantic != happy_index_ || phase == deskbot_face::Phase::Exit) {
            Close();
            return false;
        }
        if (phase != deskbot_face::Phase::Body) return false;
        if (!Ready()) return false;
        const unsigned requested = clock / 40U;
        if (requested >= expected_frames_) {
            Close();
            return false;
        }
        if (int(requested) < decoded_ || int(requested) - decoded_ > 4) {
            ESP_LOGW("EfcHappy", "frame deadline missed; using layered happy");
            Close();
            return false;
        }

        if (int(requested) == decoded_) return true;
        const int64_t start = esp_timer_get_time();
        while (decoded_ < int(requested)) {
            if (esp_efc_dec_frame(decoder_, decoded_ + 1, pixels_) != ESP_EFC_OK) {
                ESP_LOGW("EfcHappy", "decode failed at %d; using layered happy", decoded_ + 1);
                Close();
                return false;
            }
            ++decoded_;
            ++samples_;
        }
        const auto elapsed = uint32_t(esp_timer_get_time() - start);
        decode_total_us_ += elapsed;
        max_tick_us_ = std::max(max_tick_us_, elapsed);

        return true;
    }

    bool Ready() const { return decoder_ && pixels_; }

    void Copy(const deskbot_face::Region& area, uint16_t* output) const {
        for (int y = area.y; y < area.y + area.h; ++y) {
            const int offset = y * Side + area.x;
            for (int x = 0; x < area.w; ++x)
                output[offset + x] = __builtin_bswap16(pixels_[offset + x]);
        }
    }

private:
    static constexpr int Side = deskbot_face::kSide;
    esp_efc_dec_handle_t decoder_ = nullptr;
    uint16_t* pixels_ = nullptr;
    unsigned expected_frames_ = 0, samples_ = 0;
    int happy_index_ = -1, decoded_ = -1;
    uint64_t decode_total_us_ = 0;
    uint32_t max_tick_us_ = 0;
};
