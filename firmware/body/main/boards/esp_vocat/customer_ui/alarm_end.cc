/*
 * SPDX-FileCopyrightText: 2024-2025 Espressif Systems (Shanghai) CO LTD
 * SPDX-License-Identifier: CC0-1.0
 */

#include "alarm_end.h"
#include "alarm_manager.h"
#include "alarm_sleep_24h.h"
#include "application.h"
#include "interaction_ticket.h"
#include "assets/lang_config.h"
#include "clock_face.h"
#include "clock_state.h"
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
#include "system_info.h"
#include "studio_display_lab.h"
#include <esp_log.h>
#endif
#include <array>

namespace {
namespace face = deskbot_clock_face;
namespace scene = deskbot_tool_scene;
constexpr int kTimer = DESKBOT_CLOCK_ALARM_COUNT;

struct Reminder {
    int index = -1;
    int minute = 0;
    bool snoozed = false;
};
std::array<Reminder, DESKBOT_CLOCK_ALARM_COUNT + 1> queue{};
std::size_t length = 0;
Reminder current;
unsigned generation = 0;
lv_obj_t *page, *status;
face::Readout readout{};

void Render() {
    if (!status || current.index < 0) return;
    readout.Set(current.minute / 60, current.minute % 60);
    const auto accent = lv_color_hex(current.index == kTimer ? DESKBOT_TOOL_CLOCK_TIMER_ACCENT
                                                            : DESKBOT_TOOL_CLOCK_ALARM_ACCENT);
    for (auto* field : {readout.left, readout.colon, readout.right}) {
        lv_obj_set_style_text_color(lv_obj_get_child(field, 0), accent, 0);
    }
    face::SetText(status, current.snoozed ? "稍后提醒时间到" : current.index == kTimer ? "番茄钟时间到" : "时间到");
}

void ShowNext() {
    const auto ticket = ++generation;
    if (!length) {
        current = {};
        // On the home transition the display owner switches from LVGL back to GFX.
        Application::GetInstance().Schedule([ticket] {
            if (esp_lv_adapter_lock(-1) != ESP_OK) return;
            const char* page_id = ui_bridge_get_current_page();
            const bool dismiss = ticket == generation && page_id && !strcmp(page_id, PAGE_TIME_UP);
            esp_lv_adapter_unlock();
            if (dismiss) main_ui_switch_page(UI_BRIDGE_PAGE_HOME);
        });
        return;
    }
    current = queue[0];
    for (std::size_t i = 1; i < length; ++i) queue[i - 1] = queue[i];
    --length;
#if defined(DESKBOT_DISPLAY_LAB_ENABLE) && DESKBOT_N32R16_PROFILE
    if (current.index == kTimer) deskbot_display_lab::ReminderDue();
#endif
    main_ui_switch_page(PAGE_TIME_UP);
    Render();
#if defined(DESKBOT_DISPLAY_LAB_ENABLE) && DESKBOT_N32R16_PROFILE
    deskbot_display_lab::PageReady(PAGE_TIME_UP);
#endif
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
    ESP_LOGI("DisplayLab", "reminder shown kind=%s", current.index == kTimer ? "timer" : "alarm");
#endif
    const auto origin = deskbot_daily::Capture(false);
    Application::GetInstance().WakeWordInvoke(
        current.index == kTimer ? "番茄钟时间到" : "闹钟时间到",
        [ticket, origin](bool after_open) {
            using namespace deskbot_interaction;
            if (esp_lv_adapter_lock(-1) != ESP_OK) return false;
            const char* id = ui_bridge_get_current_page();
            const bool active = ticket == generation && id && !strcmp(id, PAGE_TIME_UP);
            const auto now = deskbot_daily::Capture(false);
            esp_lv_adapter_unlock();
            if (after_open) return StillOwned(Event::Reminder, origin, now, active);

            const auto action = Decide(Event::Reminder, origin, now, active);
            if (action == Action::Cancel) return false;
#if !CONFIG_USE_AFE_WAKE_WORD && !CONFIG_USE_CUSTOM_WAKE_WORD
            // Non-AFE wake already plays the popup after opening the channel.
            if (action == Action::Announce) return true;
#endif
            Application::GetInstance().PlaySound(Lang::Sounds::OGG_POPUP);
            return action == Action::Announce;
        });
}

void Enqueue(Reminder next) {
    if (current.index == next.index) return;
    for (std::size_t i = 0; i < length; ++i) {
        if (queue[i].index == next.index) return;
    }
    if (length == queue.size()) return;
    queue[length++] = next;
    if (current.index < 0) ShowNext();
}

void Cancel(int index, bool all_clock) {
    const auto match = [index, all_clock](Reminder reminder) {
        return reminder.index >= 0 && (all_clock ? reminder.index < kTimer : reminder.index == index);
    };
    std::size_t kept = 0;
    for (std::size_t i = 0; i < length; ++i) {
        if (!match(queue[i])) queue[kept++] = queue[i];
    }
    length = kept;
    if (match(current)) ShowNext();
}

void Stop(lv_event_t*) {
    if (current.index < 0) return;
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
    ESP_LOGI("DisplayLab", "reminder stopped kind=%s", current.index == kTimer ? "timer" : "alarm");
#endif
    ShowNext();
}

void Snooze(lv_event_t*) {
    if (current.index < 0) return;
    if (current.index == kTimer) {
        alarm_pomodoro_start_minutes(deskbot_clock::kSnoozeMinutes);
    } else if (!alarm_sleep_24h_snooze(current.index)) {
        face::SetText(status, "保存失败");
        return;
    }
    ShowNext();
}
}  // namespace

lv_obj_t* alarm_time_up_create_with_parent(lv_obj_t* parent) {
    page = lv_obj_create(parent);
    deskbot_tool_face::Surface(page);
    lv_obj_add_flag(page, LV_OBJ_FLAG_HIDDEN);
    return page;
}

void alarm_time_up_visible(lv_obj_t*, bool active) {
    if (!active) return;
    if (!status) {
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
        SystemInfo::LogHeapPhase("reminder-widgets-before");
#endif
        face::Frame(page, face::Kind::Alarm, "闹钟", false, false);
        readout = face::Time(page);
        status = face::Status(page);
        auto* dismiss = face::Button(page, scene::kReminderDismiss);
        auto* snooze = face::Button(page, scene::kReminderSnooze);
        DESKBOT_BIND_REMINDER_DISMISS(dismiss, page);
        DESKBOT_BIND_REMINDER_SNOOZE(snooze, page);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
        SystemInfo::LogHeapPhase("reminder-widgets-after");
#endif
    }
    Render();
}

void alarm_time_up_queue_timer() { Enqueue({kTimer, 0, false}); }
void alarm_time_up_queue_clock(int index, int minute, bool snoozed) { Enqueue({index, minute, snoozed}); }
void alarm_time_up_cancel_timer() { Cancel(kTimer, false); }
void alarm_time_up_cancel_clock(int index) { Cancel(index, index < 0); }
bool alarm_time_up_clock_pending(int index) {
    if (index < 0 || index >= kTimer) return false;
    if (current.index == index) return true;
    for (std::size_t i = 0; i < length; ++i) {
        if (queue[i].index == index) return true;
    }
    return false;
}
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
bool alarm_time_up_is_timer_current() { return current.index == kTimer; }
#endif
