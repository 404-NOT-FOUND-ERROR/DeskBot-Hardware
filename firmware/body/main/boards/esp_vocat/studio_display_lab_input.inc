namespace deskbot_display_lab {
namespace {

constexpr const char* kTag = "DisplayLab";
constexpr int64_t kActionLifetimeUs = 750000;
constexpr uint8_t kReleaseSample = 2;

struct Touch {
    Action action = Action::None;
    uint8_t step = 0;
    bool cancelled = false;
    int64_t deadline_us = 0;
    char request_id[97]{};
};

portMUX_TYPE touch_mux = portMUX_INITIALIZER_UNLOCKED;
Touch pending;
lv_indev_read_cb_t physical_read = nullptr;
lv_point_t physical_point;
bool replay_physical_press = false;

#if DESKBOT_N32R16_PROFILE
const char* Destination(Action action) {
    switch (action) {
        case Action::MenuOpen:
        case Action::MemoBack: return PAGE_MUYU;
        case Action::MemoOpen:
        case Action::AlarmBack: return DESKBOT_DISPLAY_MEMO_PAGE_ID;
        case Action::AlarmOpen:
        case Action::TimerBack: return PAGE_SLEEP;
        case Action::TimerOpen:
        case Action::ShellBack: return PAGE_POMODORO;
        case Action::MenuBack:
        case Action::ReminderStop: return UI_BRIDGE_PAGE_HOME;
        case Action::TimerTest: return PAGE_TIME_UP;
        case Action::MuyuTap: return PAGE_MUYU;
        case Action::ShellOpen:
        case Action::ShellToHome: return "SHELL";
        case Action::ShellLive:
        case Action::ShellToLive: return "SHELL_LIVE";
        case Action::ShellArchive: return "SHELL_ARCHIVE";
        default: return nullptr;
    }
}

enum class TimingState { Inactive, Waiting, Completed, Superseded, TimedOut, TransferFailed };

struct Timing {
    TimingState state = TimingState::Inactive;
    Touch touch;
    const char* page = nullptr;
    uint32_t generation = 0;
    int64_t origin_us = 0, page_us = 0, first_us = 0, frame_us = 0;
    int64_t render_us = 0, convert_us = 0, submit_us = 0;
    uint32_t swap_total_us = 0, lcd_total_us = 0;
    uint32_t pixels = 0, blocks = 0;
};

struct LvglTransfer {
    uint32_t generation = 0;
    uint32_t pixels = 0;
    bool last = false;
    int64_t convert_us = 0, submit_us = 0;
};

Timing timing;
LvglTransfer transfer;
uint32_t generation = 0;

void BeginTiming(const Touch& current, int64_t released_us) {
    const auto* destination = Destination(current.action);
    if (!destination) return;
    const bool timer = current.action == Action::TimerTest;
    portENTER_CRITICAL(&touch_mux);
    timing = {};
    timing.state = TimingState::Waiting;
    timing.touch = current;
    timing.touch.deadline_us = released_us + (timer ? 80000000 : 2000000);
    timing.page = destination;
    timing.origin_us = timer ? 0 : released_us;
    if (++generation == 0) ++generation;
    timing.generation = generation;
    portEXIT_CRITICAL(&touch_mux);
}

void SupersedeTiming() {
    portENTER_CRITICAL(&touch_mux);
    if (timing.state == TimingState::Waiting) timing.state = TimingState::Superseded;
    portEXIT_CRITICAL(&touch_mux);
}

const char* TimingResult(TimingState state) {
    switch (state) {
        case TimingState::Completed: return "completed";
        case TimingState::Superseded: return "superseded";
        case TimingState::TransferFailed: return "transfer_failed";
        default: return "timed_out";
    }
}
#endif

bool CanExecute(Action action) {
    const auto runtime = deskbot_studio_runtime::Read();
    if (runtime.application.phase != deskbot_studio_runtime::Phase::Settled
            || runtime.page.phase != deskbot_studio_runtime::Phase::Settled) return false;
    const auto app = static_cast<DeviceState>(runtime.application.value);
    if (app != kDeviceStateIdle && app != kDeviceStateListening && app != kDeviceStateSpeaking) return false;
    if (action == Action::HomeTap && app == kDeviceStateSpeaking) return false;
    if (action == Action::TimerTest && app != kDeviceStateIdle) return false;
    if (action == Action::ReminderStop && !alarm_time_up_is_timer_current()) return false;
    const char* page = PAGE_MUYU;
    switch (action) {
        case Action::HomeTap:
        case Action::MenuOpen:
        case Action::TimerTest: page = UI_BRIDGE_PAGE_HOME; break;
        case Action::MemoBack:
        case Action::AlarmOpen: page = DESKBOT_DISPLAY_MEMO_PAGE_ID; break;
        case Action::AlarmBack:
        case Action::TimerOpen: page = PAGE_SLEEP; break;
        case Action::TimerBack: page = PAGE_POMODORO; break;
        case Action::ReminderStop: page = PAGE_TIME_UP; break;
#if DESKBOT_N32R16_PROFILE
        case Action::ShellOpen: page = PAGE_POMODORO; break;
        case Action::ShellBack:
        case Action::ShellLive:
            return deskbot_shell::Showing(deskbot_shell::View::Home);
        case Action::ShellArchive:
        case Action::ShellToHome:
            return deskbot_shell::Showing(deskbot_shell::View::Live);
        case Action::ShellToLive:
            return deskbot_shell::Showing(deskbot_shell::View::Archive);
#endif
        default: break;
    }
    for (const auto* node = s_page_list; node; node = node->next) {
        if (std::strcmp(node->page_id, page) == 0)
            return *node->container && !lv_obj_has_flag(*node->container, LV_OBJ_FLAG_HIDDEN);
    }
    return false;
}

lv_point_t Point(Action action, bool start) {
    constexpr int center_x = DESKBOT_DISPLAY_SCREEN_WIDTH / 2;
    constexpr int center_y = DESKBOT_DISPLAY_SCREEN_HEIGHT / 2;
    if (action == Action::HomeTap) {
        return {center_x + DESKBOT_DISPLAY_HOME_CHAT_OFFSET_X, center_y + DESKBOT_DISPLAY_HOME_CHAT_OFFSET_Y};
    }
    const auto center = [](const deskbot_tool_scene::Object& spec) {
        return lv_point_t{spec.x + spec.w / 2, spec.y + spec.h / 2};
    };
    if (action == Action::MuyuTap) return center(deskbot_tool_scene::kWoodfishStrike);
    if (action == Action::ReminderStop) return center(deskbot_tool_scene::kReminderDismiss);
#if DESKBOT_N32R16_PROFILE
    switch (action) {
        case Action::ShellLive: return center(deskbot_tool_scene::kShellHomeRecognition);
        case Action::ShellArchive: return center(deskbot_tool_scene::kShellLiveArchive);
        case Action::ShellToLive: return center(deskbot_tool_scene::kShellArchiveRecognition);
        case Action::ShellToHome: return center(deskbot_tool_scene::kShellLiveHome);
        default: break;
    }
#endif
    constexpr int width = DESKBOT_DISPLAY_SCREEN_WIDTH;
    constexpr int depth = DESKBOT_DISPLAY_SWIPE_EDGE_DEPTH;
    constexpr int minimum = DESKBOT_DISPLAY_SWIPE_MIN_DISTANCE;
    constexpr int distance = std::max(50, minimum);
    if (action == Action::MenuOpen || action == Action::MemoOpen ||
        action == Action::AlarmOpen || action == Action::TimerOpen || action == Action::ShellOpen) {
        constexpr int left = std::min(depth / 2, width - 1 - minimum);
        return {start ? left : std::min(width - 1, left + distance), center_y};
    }
    constexpr int right = std::max(width - 1 - (depth - 1) / 2, minimum);
    return {start ? right : std::max(0, right - distance), center_y};
}

void Read(lv_indev_t* input, lv_indev_data_t* data) {
    if (replay_physical_press) {
        data->point = physical_point;
        data->state = LV_INDEV_STATE_PRESSED;
        replay_physical_press = false;
        return;
    }
    physical_read(input, data);
#if DESKBOT_N32R16_PROFILE
    if (data->state == LV_INDEV_STATE_PRESSED) SupersedeTiming();
#endif
    portENTER_CRITICAL(&touch_mux);
    const Touch current = pending;
    portEXIT_CRITICAL(&touch_mux);
    if (current.action == Action::None) return;

    const int64_t now_us = esp_timer_get_time();
    bool cancelled = data->state == LV_INDEV_STATE_PRESSED
        || (current.step == 0 && lv_indev_get_state(input) == LV_INDEV_STATE_PRESSED)
        || now_us >= current.deadline_us || !CanExecute(current.action);
    const bool timer = current.action == Action::TimerTest;
    const bool released = timer || current.step == kReleaseSample;
    portENTER_CRITICAL(&touch_mux);
    cancelled |= pending.cancelled;
    if (cancelled || released) pending = {};
    else ++pending.step;
    portEXIT_CRITICAL(&touch_mux);
    if (cancelled && current.step != 0) {
        // End the synthetic press first so LVGL sees the real press as a
        // fresh gesture, even if it arrived during the synthetic swipe.
        s_gesture_state.active = false;
        s_gesture_state.handled = false;
        lv_indev_reset(input, nullptr);
        replay_physical_press = data->state == LV_INDEV_STATE_PRESSED;
        physical_point = data->point;
        data->state = LV_INDEV_STATE_RELEASED;
        data->continue_reading = replay_physical_press;
    }
#if DESKBOT_N32R16_PROFILE
    if (!cancelled && released) {
        SupersedeTiming();
        PollTiming();
    }
#endif
    if (timer) {
        // Start the production countdown without pressing a control or storing a preset.
        if (!cancelled) cancelled = !alarm_pomodoro_start_diagnostic_minute();
#if DESKBOT_N32R16_PROFILE
        if (!cancelled) BeginTiming(current, now_us);
#endif
        char at_ms[21];
        deskbot_studio_link::Decimal64(static_cast<uint64_t>(now_us / 1000), at_ms);
        ESP_LOGI(kTag, "action timer-test %s req=%s at_ms=%s",
                 cancelled ? "cancelled" : "started", current.request_id, at_ms);
        return;
    }
    if (!cancelled) {
#if DESKBOT_N32R16_PROFILE
        if (released) BeginTiming(current, now_us);
#endif
        data->point = Point(current.action, current.step == 0);
        data->state = released ? LV_INDEV_STATE_RELEASED : LV_INDEV_STATE_PRESSED;
        data->continue_reading = false;
    }
    if (cancelled || released) {
        char at_ms[21];
        deskbot_studio_link::Decimal64(static_cast<uint64_t>(now_us / 1000), at_ms);
        ESP_LOGI(kTag, "touch %s %s req=%s at_ms=%s", Name(current.action),
                 cancelled ? "cancelled" : "released", current.request_id, at_ms);
    }
}

void Attach(lv_indev_t* input) {
    if (esp_lv_adapter_lock(-1) != ESP_OK) return;
    const auto read = lv_indev_get_read_cb(input);
    portENTER_CRITICAL(&touch_mux);
    const bool attach = read && !physical_read;
    if (attach) physical_read = read;
    portEXIT_CRITICAL(&touch_mux);
    if (attach) lv_indev_set_read_cb(input, Read);
    esp_lv_adapter_unlock();
}

}  // namespace

bool QueueTouch(Action action, const char* request_id) {
    const int64_t deadline = esp_timer_get_time() + kActionLifetimeUs;
    const size_t length = std::strlen(request_id);
    if (action == Action::None || length >= sizeof(pending.request_id)) return false;
    portENTER_CRITICAL(&touch_mux);
    const bool queued = physical_read && pending.action == Action::None;
    if (queued) {
        pending.action = action;
        pending.deadline_us = deadline;
        std::memcpy(pending.request_id, request_id, length + 1);
    }
    portEXIT_CRITICAL(&touch_mux);
    return queued;
}

void CancelTouch() {
    portENTER_CRITICAL(&touch_mux);
    if (pending.action != Action::None) pending.cancelled = true;
    portEXIT_CRITICAL(&touch_mux);
#if DESKBOT_N32R16_PROFILE
    SupersedeTiming();
#endif
}

void LogMemory(const char* request_id) {
    SystemInfo::LogHeapSample("req", request_id);
}

void PageReady(const char* page) {
#if DESKBOT_N32R16_PROFILE
    const auto now = esp_timer_get_time();
    portENTER_CRITICAL(&touch_mux);
    if (timing.state == TimingState::Waiting) {
        if (!timing.origin_us || timing.page_us || std::strcmp(timing.page, page))
            timing.state = TimingState::Superseded;
        else
            timing.page_us = now;
    }
    portEXIT_CRITICAL(&touch_mux);
#else
    (void)page;
#endif
}

#if DESKBOT_N32R16_PROFILE
void ReminderDue() {
    const auto now = esp_timer_get_time();
    portENTER_CRITICAL(&touch_mux);
    if (timing.state == TimingState::Waiting && timing.touch.action == Action::TimerTest && !timing.origin_us)
        timing.origin_us = now;
    portEXIT_CRITICAL(&touch_mux);
}

void PollTiming() {
    const auto now = esp_timer_get_time();
    Timing sample;
    portENTER_CRITICAL(&touch_mux);
    if (timing.state == TimingState::Waiting && now >= timing.touch.deadline_us)
        timing.state = TimingState::TimedOut;
    if (timing.state != TimingState::Waiting) {
        sample = timing;
        timing.state = TimingState::Inactive;
    }
    portEXIT_CRITICAL(&touch_mux);
    if (sample.state == TimingState::Inactive) return;

    char origin[21], ready[21], first[21], frame[21];
    char render[21], convert[21], submit[21];
    deskbot_studio_link::Decimal64(sample.origin_us, origin);
    deskbot_studio_link::Decimal64(sample.page_us, ready);
    deskbot_studio_link::Decimal64(sample.first_us, first);
    deskbot_studio_link::Decimal64(sample.frame_us, frame);
    deskbot_studio_link::Decimal64(sample.render_us, render);
    deskbot_studio_link::Decimal64(sample.convert_us, convert);
    deskbot_studio_link::Decimal64(sample.submit_us, submit);
    ESP_LOGI(kTag, "present action=%s req=%s page=%s state=%s origin_us=%s page_us=%s first_us=%s frame_us=%s pixels=%lu blocks=%lu"
                   " render_us=%s convert_us=%s submit_us=%s swap_total_us=%lu lcd_total_us=%lu",
             Name(sample.touch.action), sample.touch.request_id, sample.page, TimingResult(sample.state),
             origin, ready, first, frame, (unsigned long)sample.pixels, (unsigned long)sample.blocks,
             render, convert, submit, (unsigned long)sample.swap_total_us, (unsigned long)sample.lcd_total_us);
}

void LvglRenderStart() {
    const auto now = esp_timer_get_time();
    portENTER_CRITICAL(&touch_mux);
    if (timing.state == TimingState::Waiting && timing.page_us && !timing.render_us &&
        std::strcmp(timing.page, UI_BRIDGE_PAGE_HOME)) timing.render_us = now;
    portEXIT_CRITICAL(&touch_mux);
}

extern "C" void deskbot_display_lab_lvgl_submit(uint32_t pixels, bool last, int64_t convert_start_us) {
    const auto now = esp_timer_get_time();
    portENTER_CRITICAL(&touch_mux);
    transfer.generation = 0;
    if (timing.state == TimingState::Waiting && timing.render_us && convert_start_us >= timing.render_us)
        transfer = {timing.generation, pixels, last, convert_start_us, now};
    portEXIT_CRITICAL(&touch_mux);
}

extern "C" void IRAM_ATTR deskbot_display_lab_lvgl_done() {
    portENTER_CRITICAL_ISR(&touch_mux);
    if (transfer.generation && transfer.generation == timing.generation && timing.state == TimingState::Waiting) {
        const auto now = esp_timer_get_time();
        if (!timing.blocks) {
            timing.first_us = now;
            timing.convert_us = transfer.convert_us;
            timing.submit_us = transfer.submit_us;
        }
        timing.swap_total_us += uint32_t(transfer.submit_us - transfer.convert_us);
        timing.lcd_total_us += uint32_t(now - transfer.submit_us);
        timing.pixels += transfer.pixels;
        ++timing.blocks;
        if (transfer.last && now <= timing.touch.deadline_us) {
            timing.frame_us = now;
            timing.state = TimingState::Completed;
        }
    }
    transfer.generation = 0;
    portEXIT_CRITICAL_ISR(&touch_mux);
}

extern "C" void deskbot_display_lab_lvgl_failed() {
    portENTER_CRITICAL(&touch_mux);
    if (transfer.generation && transfer.generation == timing.generation && timing.state == TimingState::Waiting)
        timing.state = TimingState::TransferFailed;
    transfer.generation = 0;
    portEXIT_CRITICAL(&touch_mux);
}

extern "C" uint32_t deskbot_display_lab_gfx_begin() {
    portENTER_CRITICAL(&touch_mux);
    const uint32_t token = timing.state == TimingState::Waiting && timing.page_us &&
        !std::strcmp(timing.page, UI_BRIDGE_PAGE_HOME) ? timing.generation : 0;
    portEXIT_CRITICAL(&touch_mux);
    return token;
}

extern "C" void deskbot_display_lab_gfx_done(uint32_t token, int64_t first, int64_t last,
                                               uint32_t pixels, uint32_t blocks) {
    if (!token || pixels != DISPLAY_WIDTH * DISPLAY_HEIGHT || !blocks) return;
    portENTER_CRITICAL(&touch_mux);
    if (token == timing.generation && timing.state == TimingState::Waiting &&
        first >= timing.page_us && last <= timing.touch.deadline_us) {
        timing.first_us = first;
        timing.frame_us = last;
        timing.pixels = pixels;
        timing.blocks = blocks;
        timing.state = TimingState::Completed;
    }
    portEXIT_CRITICAL(&touch_mux);
}
#endif

}  // namespace deskbot_display_lab
