/*
 * SPDX-FileCopyrightText: 2024-2025 Espressif Systems (Shanghai) CO LTD
 * SPDX-License-Identifier: CC0-1.0
 */

#include "alarm_pomodoro.h"
#include "alarm_end.h"
#include "alarm_manager.h"
#include "clock_face.h"
#include "clock_state.h"
#include "settings.h"
#include "system_info.h"
#if DESKBOT_N32R16_PROFILE && CONFIG_DESKBOT_STUDIO_COMMON_REQUEST_ENABLE && CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && CONFIG_DESKBOT_STUDIO_USB_DIAGNOSTIC_ENABLE
#include "../studio_focus.h"
#include "../studio_role_player.h"
#include "../studio_runtime_state.h"
#include "application.h"
#include "board.h"
#include "display/emote_display.h"
#endif

namespace {
namespace face = deskbot_clock_face;
namespace scene = deskbot_tool_scene;
using deskbot_clock::Phase;

constexpr int kMax = DESKBOT_TOOL_CLOCK_MAX_MINUTES;
constexpr int kHalf = DESKBOT_TOOL_CLOCK_HALF_ANGLE;
constexpr int kAccent = DESKBOT_TOOL_CLOCK_TIMER_ACCENT;

deskbot_clock::Countdown countdown;
int preset[2] = {DESKBOT_TOOL_CLOCK_FOCUS_MINUTES, DESKBOT_TOOL_CLOCK_REST_MINUTES};
int mode = 0;
face::Adjustment adjust;
bool has_draft = false;
bool visible = false;
int draft_minutes = 0;
int rendered_seconds = -1;
int rendered_angle = -1;
int rendered_mode = -1;
int rendered_phase = -1;
lv_obj_t *page, *status, *run, *run_icon, *reset, *ring, *readout_touch, *progress, *markers[2];
face::Readout readout{};
face::Modes modes{};

int Seconds(uint32_t now) { return (countdown.Remaining(now) + 999) / 1000; }

void SavePresets() {
    Settings prefs("deskbot_clock", true);
    prefs.SetInt("presets", preset[0] | (preset[1] << 8));
}

void Show(lv_obj_t* object, bool show) {
    if (show) lv_obj_remove_flag(object, LV_OBJ_FLAG_HIDDEN);
    else lv_obj_add_flag(object, LV_OBJ_FLAG_HIDDEN);
}

void Update(uint32_t now) {
    if (!visible || !run) return;
    const auto phase = countdown.phase;
    const int seconds = has_draft ? draft_minutes * 60 : Seconds(now);
    rendered_seconds = seconds;
    static constexpr const char* captions[] = {"", "进行中", "已暂停", "本轮完成"};
    static constexpr const char* actions[] = {"开始", "暂停", "继续", "再来一次"};
    const int state = static_cast<int>(phase);
    readout.Set(seconds / 60, seconds % 60);
    face::SetText(status, captions[state]);
    const bool ready = phase == Phase::Ready;
    if (state != rendered_phase) {
        auto* run_label = lv_obj_get_child(run, 1);
        face::SetText(run_label, actions[state]);
        face::SetText(run_icon, phase == Phase::Running ? LV_SYMBOL_PAUSE : LV_SYMBOL_PLAY);
        lv_obj_update_layout(run);
        lv_obj_align_to(run_icon, run_label, LV_ALIGN_OUT_LEFT_MID, -4, 0);
        Show(reset, scene::Active(scene::kTimerReset, state));
        const auto active = [state](lv_obj_t* control, const scene::Object& spec) {
            if (scene::Active(spec, state)) lv_obj_add_flag(control, LV_OBJ_FLAG_CLICKABLE);
            else lv_obj_remove_flag(control, LV_OBJ_FLAG_CLICKABLE);
        };
        active(ring, scene::kTimerRing);
        active(readout_touch, scene::kTimerReadout);
        for (auto* marker : markers) Show(marker, ready);
    }
    if (state != rendered_phase || mode != rendered_mode) {
        modes.Set(mode == 1, kAccent, ready || phase == Phase::Done);
    }
    rendered_phase = state;
    rendered_mode = mode;
    const int angle = (seconds * kHalf + kMax * 30) / (kMax * 60);
    if (angle == rendered_angle) return;
    rendered_angle = angle;
    face::SetProgress(progress, -angle, angle);
    Show(progress, angle > 0);
    for (int i = 0; i < 2; ++i) {
        const auto point = face::Polar(i ? angle : 360 - angle, DESKBOT_TOOL_CLOCK_RADIUS);
        lv_obj_set_pos(markers[i], point.x - 5, point.y - 5);
    }
}

void Tick(lv_timer_t*) {
    const auto now = lv_tick_get();
    const bool due = countdown.FinishIfDue(now);
    if (due) alarm_time_up_queue_timer();
    if (due || (!has_draft && rendered_seconds != Seconds(now))) Update(now);
}

void Repaint() { Update(lv_tick_get()); }

void StartMinutes(int minutes) {
    countdown.Prepare(minutes);
    countdown.Start(lv_tick_get());
    has_draft = false;
    adjust.Cancel();
    Repaint();
}

void Control(lv_event_t* event) {
    const auto now = lv_tick_get();
    if (countdown.Control(now, preset[mode], lv_event_get_user_data(event) != nullptr)) {
        alarm_time_up_queue_timer();
    }
    Update(now);
}

void Mode(lv_event_t* event) {
    if (countdown.phase == Phase::Running || countdown.phase == Phase::Paused) return;
    mode = lv_event_get_user_data(event) ? 1 : 0;
    countdown.Prepare(preset[mode]);
    Repaint();
}

void Adjust(lv_event_t* event) {
    if (!visible || countdown.phase != Phase::Ready) return;
    const auto code = lv_event_get_code(event);
    const bool circular = lv_event_get_current_target_obj(event) == ring;
    if (code != LV_EVENT_PRESSED && code != LV_EVENT_PRESSING &&
        code != LV_EVENT_RELEASED && code != LV_EVENT_PRESS_LOST) return;
    const auto point = face::Point(event);
    if (code == LV_EVENT_PRESSED) {
        adjust.Begin(point, preset[mode]);
        has_draft = true;
        if (circular) ui_bridge_claim_touch_gesture();
    }
    if (!adjust.active) return;
    if (code != LV_EVENT_PRESS_LOST) {
        draft_minutes = circular ? face::TimerMinutesAt(face::Angle(point))
                                  : std::clamp(adjust.initial + adjust.Steps(point), 1, kMax);
    }
    if (code == LV_EVENT_RELEASED || code == LV_EVENT_PRESS_LOST) {
        has_draft = false;
        adjust.Cancel();
        if (code == LV_EVENT_RELEASED && draft_minutes != preset[mode]) {
            preset[mode] = draft_minutes;
            countdown.Prepare(draft_minutes);
            SavePresets();
        }
    }
    Repaint();
}

void CreateWidgets() {
    SystemInfo::LogHeapPhase("timer-widgets-before");
    face::Frame(page, face::Kind::Timer, "番茄钟");
    progress = face::Progress(page);
    for (int i = 0; i < 2; ++i) {
        markers[i] = lv_obj_create(page);
        lv_obj_remove_style_all(markers[i]);
        lv_obj_set_size(markers[i], 10, 10);
        lv_obj_set_style_radius(markers[i], LV_RADIUS_CIRCLE, 0);
        lv_obj_set_style_bg_color(markers[i], lv_color_hex(kAccent), 0);
        lv_obj_set_style_bg_opa(markers[i], LV_OPA_COVER, 0);
        lv_obj_remove_flag(markers[i], LV_OBJ_FLAG_CLICKABLE);
        lv_obj_remove_flag(markers[i], LV_OBJ_FLAG_SCROLLABLE);
    }
    ring = face::RingTouch(page, scene::kTimerRing);
    DESKBOT_BIND_TIMER_RING(ring, page);
    readout = face::Time(page);
    status = face::Status(page);
    readout_touch = lv_obj_create(page);
    lv_obj_remove_style_all(readout_touch);
    lv_obj_remove_flag(readout_touch, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_flag(readout_touch, LV_OBJ_FLAG_PRESS_LOCK);
    deskbot_tool_face::Place(readout_touch, scene::kTimerReadout);
    DESKBOT_BIND_TIMER_READOUT(readout_touch, page);
    modes = {face::Button(page, scene::kTimerModeLeft), face::Button(page, scene::kTimerModeRight)};
    DESKBOT_BIND_TIMER_MODE_LEFT(modes.left, page);
    DESKBOT_BIND_TIMER_MODE_RIGHT(modes.right, page);
    run = face::Button(page, scene::kTimerRun);
    DESKBOT_BIND_TIMER_RUN(run, page);
    lv_obj_align(lv_obj_get_child(run, 1), LV_ALIGN_CENTER, 9, 0);
    run_icon = deskbot_tool_face::Label(run, "", DESKBOT_TOOL_CLOCK_INK, &lv_font_montserrat_14);
    reset = face::Button(page, scene::kTimerReset);
    DESKBOT_BIND_TIMER_RESET(reset, page);
    lv_obj_set_style_text_font(lv_obj_get_child(reset, 1), &lv_font_montserrat_20, 0);
    SystemInfo::LogHeapPhase("timer-widgets-after");
}
}  // namespace

lv_obj_t* alarm_pomodoro_create_with_parent(lv_obj_t* parent) {
    Settings prefs("deskbot_clock");
    const int saved = prefs.GetInt("presets", preset[0] | (preset[1] << 8));
    for (int i = 0; i < 2; ++i) {
        const int minutes = (saved >> (8 * i)) & 255;
        if (minutes >= 1 && minutes <= kMax) preset[i] = minutes;
    }
    countdown.Prepare(preset[mode]);
    page = lv_obj_create(parent);
    deskbot_tool_face::Surface(page);
    lv_obj_add_flag(page, LV_OBJ_FLAG_HIDDEN);
    lv_timer_create(Tick, 250, nullptr);
    return page;
}

void alarm_pomodoro_visible(lv_obj_t*, bool active) {
    visible = active;
    has_draft = false;
    adjust.Cancel();
    if (!active) return;
    if (!run) CreateWidgets();
    Repaint();
}

void alarm_pomodoro_start_minutes(int32_t minutes) {
    if (esp_lv_adapter_lock(-1) != ESP_OK) return;
    StartMinutes(std::clamp<int>(minutes, 1, kMax));
    esp_lv_adapter_unlock();
}

#ifdef DESKBOT_DISPLAY_LAB_ENABLE
bool alarm_pomodoro_start_diagnostic_minute() {
    if (countdown.phase == Phase::Running || countdown.phase == Phase::Paused) return false;
    StartMinutes(1);
    return true;
}
#endif

void alarm_pomodoro_reset_to_zero() {
    if (esp_lv_adapter_lock(-1) != ESP_OK) return;
    countdown.Clear();
    has_draft = false;
    adjust.Cancel();
    alarm_time_up_cancel_timer();
    Repaint();
    esp_lv_adapter_unlock();
}

bool alarm_pomodoro_get_status(int32_t* remaining_seconds, bool* running) {
    if (!remaining_seconds || !running || esp_lv_adapter_lock(-1) != ESP_OK) return false;
    *running = countdown.phase == Phase::Running;
    *remaining_seconds = (*running || countdown.phase == Phase::Paused) ? Seconds(lv_tick_get()) : 0;
    *running = *running && *remaining_seconds > 0;
    esp_lv_adapter_unlock();
    return true;
}

void alarm_pomodoro_start() {
    if (esp_lv_adapter_lock(-1) != ESP_OK) return;
    if (countdown.phase == Phase::Ready || countdown.phase == Phase::Done) countdown.Prepare(preset[mode]);
    countdown.Start(lv_tick_get());
    has_draft = false;
    adjust.Cancel();
    Repaint();
    esp_lv_adapter_unlock();
}

void alarm_pomodoro_pause() {
    if (esp_lv_adapter_lock(-1) != ESP_OK) return;
    const auto now = lv_tick_get();
    if (countdown.FinishIfDue(now)) alarm_time_up_queue_timer();
    else countdown.Pause(now);
    Update(now);
    esp_lv_adapter_unlock();
}

#if DESKBOT_N32R16_PROFILE && CONFIG_DESKBOT_STUDIO_COMMON_REQUEST_ENABLE && CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && CONFIG_DESKBOT_STUDIO_USB_DIAGNOSTIC_ENABLE
namespace deskbot_focus {
namespace {
Receipt last;
bool Available() {
    const auto state = deskbot_studio_runtime::ReadDisplay();
    const auto& app = state.runtime.application;
    return state.player.value == deskbot_studio_display::Player::Initialized
        && app.value == kDeviceStateIdle && !deskbot_role::ReadOwners(state.runtime).blocked;
}

// Only the application task touches the player. A late cue must not interrupt
// a conversation, a page change or another round.
void Present(uint32_t revision, int minutes) {
    if (esp_lv_adapter_lock(60) != ESP_OK) return;
    const bool current = countdown.revision == revision && countdown.phase == Phase::Running;
    esp_lv_adapter_unlock();
    bool shown = false;
    if (current && Available()) {
        auto* display = dynamic_cast<emote::EmoteDisplay*>(Board::GetInstance().GetDisplay());
        const auto handle = display ? display->GetEmoteHandle() : nullptr;
        esp_err_t result = ESP_FAIL;
        if (handle && deskbot_role::Replay(handle, "happy", result) && result == ESP_OK && Available()) {
            char text[64];
            std::snprintf(text, sizeof(text), "一起专注 %d 分钟", minutes);
            display->ShowNotification(text, 2600);
            shown = true;
        }
    }
    if (esp_lv_adapter_lock(60) == ESP_OK) {
        if (countdown.revision == revision) last.feedback = shown ? Feedback::Presented : Feedback::Skipped;
        esp_lv_adapter_unlock();
    }
}
} // namespace

bool Handle(const Command& cmd, Reply& reply) {
    const bool available = cmd.action != Action::Start || Available();
    if (esp_lv_adapter_lock(60) != ESP_OK) return false;
    if (!page) {
        esp_lv_adapter_unlock();
        return false;
    }
    const auto now = lv_tick_get();
    const bool due = countdown.FinishIfDue(now);
    if (due) alarm_time_up_queue_timer();
    reply.result = Apply(countdown, cmd, now, last, available && !due && !has_draft, preset[mode]);
    const bool changed = !std::strcmp(reply.result, "applied");
    if (changed) {
        if (cmd.action == Action::Start) mode = 0;
        has_draft = false;
        adjust.Cancel();
    }
    if (due || changed) Update(now);
    Snapshot(countdown, last, now, reply);
    esp_lv_adapter_unlock();
    if (changed && cmd.action == Action::Start) {
        Application::GetInstance().Schedule([revision = reply.revision, minutes = cmd.minutes]() {
            Present(revision, minutes);
        });
    }
    return true;
}
} // namespace deskbot_focus
#endif
