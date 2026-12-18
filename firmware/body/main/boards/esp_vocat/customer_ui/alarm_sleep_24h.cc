/*
 * SPDX-FileCopyrightText: 2024-2025 Espressif Systems (Shanghai) CO LTD
 * SPDX-License-Identifier: CC0-1.0
 */

#include "alarm_sleep_24h.h"
#include "alarm_end.h"
#include "alarm_manager.h"
#include "clock_face.h"
#include "clock_state.h"
#include "settings.h"
#include "system_info.h"
#include "src/core/lv_obj_event_private.h"
#include <array>
#include <cmath>
#include <ctime>
#include <esp_log.h>
#include <nvs_flash.h>

namespace {
namespace face = deskbot_clock_face;
namespace scene = deskbot_tool_scene;
using deskbot_clock::Alarm;
using deskbot_clock::Due;
constexpr int kCount = DESKBOT_CLOCK_ALARM_COUNT;
static_assert(kCount == deskbot_clock::kAlarmCount);
constexpr int kAccent = DESKBOT_TOOL_CLOCK_ALARM_ACCENT;
constexpr int kDayLength = deskbot_clock::kMinutesPerDay;
constexpr unsigned kFormat = 1;

struct AlarmStorage {
    uint32_t format = kFormat;
    struct Record {
        int64_t next_at, snooze_at;
        int32_t minute, last_day;
        uint32_t flags;
        uint32_t reserved;
    } rows[kCount]{};
};

std::array<Alarm, kCount> alarms{{{480}, {750, false, true}}};
lv_obj_t *page, *status, *toggle, *toggle_track, *toggle_knob;
struct AlarmPoint {
    lv_obj_t* touch;
    lv_obj_t* outline;
    lv_obj_t* dot;
};
AlarmPoint points[kCount]{};
face::Readout readout{};
face::Modes modes{};
face::Adjustment adjust;
int selected = 0;
bool minutes_field = false;
bool draft_minutes_field = false;
bool visible = false;
int draft = -1;

struct AlarmView {
    int selected = -1;
    int minute;
    bool minutes_field;
    bool once;
    std::array<int, kCount> times;
    std::array<bool, kCount> active;
};
AlarmView rendered{};

bool Save() {
    AlarmStorage data;
    for (int i = 0; i < kCount; ++i) {
        const auto& alarm = alarms[i];
        data.rows[i] = {alarm.next_at, alarm.snooze_at, alarm.minute, alarm.last_day,
                        unsigned(alarm.enabled) | (unsigned(alarm.once) << 1), 0};
    }
    nvs_handle_t handle;
    esp_err_t result = nvs_open("deskbot_alarm", NVS_READWRITE, &handle);
    if (result == ESP_OK) {
        result = nvs_set_blob(handle, "clock_records", &data, sizeof(data));
        if (result == ESP_OK) result = nvs_commit(handle);
        nvs_close(handle);
    }
    if (result != ESP_OK) ESP_LOGW("clock_alarm", "Save failed: %s", esp_err_to_name(result));
    return result == ESP_OK;
}

void Load() {
    nvs_handle_t handle;
    if (nvs_open("deskbot_alarm", NVS_READONLY, &handle) != ESP_OK) return;
    AlarmStorage data;
    std::size_t size = sizeof(data);
    const auto result = nvs_get_blob(handle, "clock_records", &data, &size);
    nvs_close(handle);
    if (result == ESP_OK && size == sizeof(data) && data.format == kFormat) {
        for (int i = 0; i < kCount; ++i) {
            const auto& row = data.rows[i];
            if (row.minute < 0 || row.minute >= kDayLength || row.flags > 3 ||
                row.next_at < 0 || row.snooze_at < 0) continue;
            alarms[i] = {row.minute, bool(row.flags & 1), bool(row.flags & 2), row.last_day,
                         row.next_at, row.snooze_at};
        }
    } else if (result == ESP_ERR_NVS_NOT_FOUND) {
        Settings legacy("deskbot_alarm");
        const int minutes = legacy.GetInt("minute", 480);
        if (legacy.GetInt("schema", 0) >= 1 && minutes >= 0 && minutes < kDayLength) {
            alarms[0].Edit(minutes, legacy.GetBool("enabled", false), false, 0);
        }
    } else {
        ESP_LOGW("clock_alarm", "Alarm records unavailable: %s", esp_err_to_name(result));
    }
}

int LocalDay(const std::tm& local) {
    return local.tm_year * 366 + local.tm_yday;
}

int64_t NextAt(time_t now, int minute, int last_day = -1, bool allow_current_minute = false) {
    if (now < deskbot_clock::kValidEpoch) return 0;
    std::tm local{};
    if (!localtime_r(&now, &local)) return 0;
    const int current_minute = local.tm_hour * 60 + local.tm_min;
    if (last_day == LocalDay(local) || minute < current_minute ||
        (minute == current_minute && !allow_current_minute)) {
        ++local.tm_mday;
    }
    local.tm_hour = minute / 60;
    local.tm_min = minute % 60;
    local.tm_sec = 0;
    local.tm_isdst = -1;
    const auto next = mktime(&local);
    return next >= deskbot_clock::kValidEpoch ? next : 0;
}

deskbot_clock_alarm_info_t Describe(const Alarm& record, time_t now) {
    int64_t scheduled = 0;
    if (record.enabled && now >= deskbot_clock::kValidEpoch) {
        if (record.once) {
            scheduled = record.next_at ? record.next_at : NextAt(now, record.minute);
        } else {
            scheduled = NextAt(now, record.minute, record.last_day, true);
        }
    }
    const bool snoozed = record.snooze_at != 0;
    const bool snooze_first = now >= deskbot_clock::kValidEpoch && snoozed &&
        (!scheduled || record.snooze_at <= scheduled);
    return {record.minute / 60, record.minute % 60, record.enabled, record.once, snoozed,
            snooze_first ? record.snooze_at : scheduled, snooze_first};
}

void Highlight(lv_obj_t* field, bool active) {
    lv_obj_set_style_text_color(lv_obj_get_child(field, 0), lv_color_hex(active ? kAccent : DESKBOT_TOOL_TEXT), 0);
}

void PositionPoints(const AlarmView& view) {
    const auto [first, second] = view.times;
    const int separation = face::Wrap(second - first + kDayLength / 2, kDayLength) - kDayLength / 2;
    // Keep both touch targets reachable when their times cluster, including around midnight.
    constexpr int minimum_separation = 96;  // 24 degrees on the 24-hour dial.
    float offset = 0;
    if (std::abs(separation) < minimum_separation) {
        const int sign = separation < 0 ? -1 : 1;
        offset = sign * (minimum_separation - std::abs(separation)) / 2.0f;
    }
    const float positions[kCount] = {first - offset, second + offset};
    for (int i = 0; i < kCount; ++i) {
        constexpr float radians_per_minute = 6.28318530718f / kDayLength;
        constexpr int center = DESKBOT_DISPLAY_SCREEN_WIDTH / 2;
        const float angle = positions[i] * radians_per_minute;
        const float x = std::sin(angle);
        const float y = -std::cos(angle);
        const auto place = [x, y](lv_obj_t* object, int radius, int size) {
            lv_obj_set_pos(object, center + std::lround(x * radius) - size / 2,
                           center + std::lround(y * radius) - size / 2);
        };
        const auto& point = points[i];
        const bool current = i == view.selected;
        const int outline = current ? 20 : 14;
        if (rendered.selected < 0 || current != (i == rendered.selected)) {
            const int size = current ? 11 : 8;
            lv_obj_set_size(point.outline, outline, outline);
            lv_obj_set_size(point.dot, size, size);
            lv_obj_set_style_border_width(point.outline, current ? 2 : 0, 0);
        }
        place(point.outline, DESKBOT_TOOL_CLOCK_RADIUS, outline);
        place(point.touch, DESKBOT_TOOL_CLOCK_POINT_RADIUS, DESKBOT_TOOL_CLOCK_TOUCH_SIZE);
    }
}

void Update() {
    if (!visible || !toggle) return;
    const auto& alarm = alarms[selected];
    const int minute = draft >= 0 ? draft : alarm.minute;
    AlarmView next{selected, minute, minutes_field, alarm.once,
                   {alarms[0].minute, alarms[1].minute}, {alarms[0].Active(), alarms[1].Active()}};
    next.times[selected] = minute;
    const bool first_draw = rendered.selected < 0;
    if (first_draw || next.minute != rendered.minute) readout.Set(minute / 60, minute % 60);
    if (first_draw || next.minutes_field != rendered.minutes_field) {
        Highlight(readout.left, !minutes_field);
        Highlight(readout.right, minutes_field);
    }
    if (first_draw || next.once != rendered.once) modes.Set(alarm.once, kAccent);
    face::SetText(status, alarm.snooze_at ? "稍后提醒已设置" : "");
    const bool enabled = next.active[selected];
    if (first_draw || enabled != rendered.active[rendered.selected]) {
        face::SetText(toggle, enabled ? "已开启" : "已关闭");
        lv_obj_set_style_bg_color(toggle_track, lv_color_hex(enabled ? kAccent : DESKBOT_TOOL_CLOCK_TRACK), 0);
        lv_obj_set_style_bg_color(toggle_knob, lv_color_hex(enabled ? DESKBOT_TOOL_CLOCK_INK : DESKBOT_TOOL_TEXT), 0);
        lv_obj_align(toggle_knob, enabled ? LV_ALIGN_RIGHT_MID : LV_ALIGN_LEFT_MID, enabled ? -3 : 3, 0);
    }
    if (next.selected != rendered.selected || next.times != rendered.times) PositionPoints(next);
    for (int i = 0; i < kCount; ++i) {
        if (first_draw || next.active[i] != rendered.active[i])
            lv_obj_set_style_bg_color(points[i].dot, lv_color_hex(next.active[i] ? kAccent : DESKBOT_TOOL_MUTED), 0);
    }
    rendered = next;
}

bool Commit(int index, const Alarm& updated, bool replace_schedule) {
    auto& record = alarms[index];
    const Alarm previous = record;
    record = updated;
    if (!Save()) {
        record = previous;
        Update();
        if (visible && status) face::SetText(status, "保存失败");
        return false;
    }
    if (replace_schedule) alarm_time_up_cancel_clock(index);
    if (selected == index) {
        adjust.Cancel();
        draft = -1;
    }
    Update();
    return true;
}

bool Edit(int index, int minute, bool enabled, bool once, time_t now = time(nullptr)) {
    auto record = alarms[index];
    record.Edit(minute, enabled, once, enabled && once ? NextAt(now, minute) : 0);
    return Commit(index, record, true);
}

bool ChangeRepeat(int index, bool once, time_t now) {
    auto record = alarms[index];
    if (record.once == once) return true;
    record.enabled = record.Active();
    record.once = once;
    record.next_at = once && record.enabled ? NextAt(now, record.minute) : 0;
    return Commit(index, record, false);
}

void Tick(lv_timer_t*) {
    const auto now = time(nullptr);
    if (now < deskbot_clock::kValidEpoch) return;
    std::tm local{};
    if (!localtime_r(&now, &local)) return;
    const int minute = local.tm_hour * 60 + local.tm_min;
    const int day = LocalDay(local);
    Due due[kCount]{};
    bool dirty = false;
    for (int i = 0; i < kCount; ++i) {
        auto& record = alarms[i];
        if (record.enabled && record.once && !record.next_at) {
            record.next_at = NextAt(now, record.minute);
            dirty = true;
        }
        due[i] = record.Poll(now, day, minute);
        dirty |= due[i] != Due::None;
    }
    if (!dirty) return;
    Save();
    Update();
    for (int i = 0; i < kCount; ++i) {
        if (due[i] != Due::None) {
            alarm_time_up_queue_clock(i, due[i] == Due::Snoozed ? minute : alarms[i].minute, due[i] == Due::Snoozed);
        }
    }
}

void Toggle(lv_event_t*) {
    const auto& alarm = alarms[selected];
    Edit(selected, alarm.minute, !alarm.Active(), alarm.once);
}

void Repeat(lv_event_t* event) {
    const bool once = lv_event_get_user_data(event) != nullptr;
    ChangeRepeat(selected, once, time(nullptr));
}

void Adjust(lv_event_t* event) {
    if (!visible) return;
    const auto code = lv_event_get_code(event);
    if (code != LV_EVENT_PRESSED && code != LV_EVENT_PRESSING &&
        code != LV_EVENT_RELEASED && code != LV_EVENT_PRESS_LOST) return;
    const auto* target = lv_event_get_current_target_obj(event);
    const bool circular = target != readout.left && target != readout.right;
    const auto point = face::Point(event);
    if (code == LV_EVENT_PRESSED) {
        const int value = alarms[selected].minute;
        draft_minutes_field = circular ? minutes_field : target == readout.right;
        adjust.Begin(point, value);
        if (circular) ui_bridge_claim_touch_gesture();
    }
    if (!adjust.active) return;
    const int range = draft_minutes_field ? 60 : 24;
    const int current = draft_minutes_field ? adjust.initial % 60 : adjust.initial / 60;
    if (code != LV_EVENT_PRESS_LOST) {
        const int value = circular ? (face::Angle(point) * range + 180) / 360 : current + adjust.Steps(point);
        const int next = face::Wrap(value, range);
        const int minute = draft_minutes_field ? (adjust.initial / 60) * 60 + next : next * 60 + adjust.initial % 60;
        if (code == LV_EVENT_PRESSING && draft == minute && minutes_field == draft_minutes_field) return;
        draft = minute;
        minutes_field = draft_minutes_field;
    }
    if (code == LV_EVENT_RELEASED || code == LV_EVENT_PRESS_LOST) {
        const int proposed = draft;
        draft = -1;
        adjust.Cancel();
        if (code == LV_EVENT_RELEASED && proposed != alarms[selected].minute) {
            const auto& alarm = alarms[selected];
            Edit(selected, proposed, alarm.enabled, alarm.once);
            return;
        }
    }
    Update();
}

lv_obj_t* Dot(lv_obj_t* parent, int size) {
    auto* dot = lv_obj_create(parent);
    lv_obj_remove_style_all(dot);
    lv_obj_remove_flag(dot, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_remove_flag(dot, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_size(dot, size, size);
    lv_obj_set_style_radius(dot, LV_RADIUS_CIRCLE, 0);
    lv_obj_center(dot);
    return dot;
}

void CreateWidgets() {
    SystemInfo::LogHeapPhase("alarm-widgets-before");
    face::Frame(page, face::Kind::Alarm, "闹钟", true);
    auto* ring = face::RingTouch(page, scene::kAlarmRing);
    DESKBOT_BIND_ALARM_RING(ring, page);
    readout = face::Time(page);
    for (auto* field : {readout.left, readout.right}) {
        lv_obj_add_flag(field, LV_OBJ_FLAG_CLICKABLE);
        lv_obj_add_flag(field, LV_OBJ_FLAG_PRESS_LOCK);

    }
    deskbot_tool_face::Place(readout.left, scene::kAlarmHour);
    deskbot_tool_face::Place(readout.right, scene::kAlarmMinute);
    DESKBOT_BIND_ALARM_HOUR(readout.left, page);
    DESKBOT_BIND_ALARM_MINUTE(readout.right, page);
    status = face::Status(page);
    modes = {face::Button(page, scene::kAlarmModeLeft), face::Button(page, scene::kAlarmModeRight)};
    DESKBOT_BIND_ALARM_MODE_LEFT(modes.left, page);
    DESKBOT_BIND_ALARM_MODE_RIGHT(modes.right, page);
    auto* control = face::Button(page, scene::kAlarmToggle);
    DESKBOT_BIND_ALARM_TOGGLE(control, page);
    toggle = lv_obj_get_child(control, 1);
    lv_obj_align(toggle, LV_ALIGN_RIGHT_MID, 0, 0);
    lv_obj_add_flag(lv_obj_get_child(control, 0), LV_OBJ_FLAG_HIDDEN);
    toggle_track = Dot(control, 22);
    lv_obj_set_width(toggle_track, 39);
    lv_obj_set_style_bg_opa(toggle_track, LV_OPA_COVER, 0);
    lv_obj_align(toggle_track, LV_ALIGN_LEFT_MID, 0, 0);
    toggle_knob = Dot(toggle_track, 16);
    lv_obj_set_style_bg_opa(toggle_knob, LV_OPA_COVER, 0);
    for (int i = 0; i < kCount; ++i) {
        auto& point = points[i];
        auto* button = point.touch = Dot(page, DESKBOT_TOOL_CLOCK_TOUCH_SIZE);
        lv_obj_add_flag(button, LV_OBJ_FLAG_CLICKABLE);
        lv_obj_add_flag(button, LV_OBJ_FLAG_ADV_HITTEST);
        lv_obj_add_event_cb(button, [](lv_event_t* event) {
            auto* hit = lv_event_get_hit_test_info(event);
            lv_area_t box;
            lv_obj_get_coords(lv_event_get_current_target_obj(event), &box);
            constexpr int radius = DESKBOT_TOOL_CLOCK_TOUCH_SIZE / 2;
            const int x = hit->point->x - box.x1 - radius;
            const int y = hit->point->y - box.y1 - radius;
            hit->res = x * x + y * y <= radius * radius;
        }, LV_EVENT_HIT_TEST, nullptr);
        point.outline = Dot(page, 20);
        lv_obj_set_style_bg_color(point.outline, lv_color_hex(DESKBOT_TOOL_SURFACE), 0);
        lv_obj_set_style_bg_opa(point.outline, LV_OPA_COVER, 0);
        lv_obj_set_style_border_color(point.outline, lv_color_hex(DESKBOT_TOOL_CLOCK_TRACK), 0);
        point.dot = Dot(point.outline, 11);
        lv_obj_set_style_bg_opa(point.dot, LV_OPA_COVER, 0);
        lv_obj_add_event_cb(button, [](lv_event_t* event) {
            // The input handler may have navigated on release before dispatching this click.
            if (!visible) return;
            auto* item = lv_event_get_current_target_obj(event);
            selected = item == points[0].touch ? 0 : 1;
            Update();
        }, LV_EVENT_SHORT_CLICKED, nullptr);
    }
    SystemInfo::LogHeapPhase("alarm-widgets-after");
}
}  // namespace

lv_obj_t* alarm_sleep_24h_create_with_parent(lv_obj_t* parent) {
    Load();
    page = lv_obj_create(parent);
    deskbot_tool_face::Surface(page);
    lv_obj_add_flag(page, LV_OBJ_FLAG_HIDDEN);
    lv_timer_create(Tick, 1000, nullptr);
    return page;
}

void alarm_sleep_24h_visible(lv_obj_t*, bool active) {
    visible = active;
    draft = -1;
    adjust.Cancel();
    if (!active) return;
    if (!toggle) CreateWidgets();
    Update();
}

bool alarm_sleep_24h_set_end_time(int32_t hour, int32_t minute) {
    if (hour < 0 || hour > 23 || minute < 0 || minute > 59 || esp_lv_adapter_lock(-1) != ESP_OK) return false;
    selected = 0;
    adjust.Cancel();
    draft = -1;
    const bool saved = Edit(0, hour * 60 + minute, true, false);
    esp_lv_adapter_unlock();
    return saved;
}

bool alarm_sleep_24h_list(deskbot_clock_alarm_info_t* records) {
    if (!records || esp_lv_adapter_lock(-1) != ESP_OK) return false;
    const auto now = time(nullptr);
    for (int i = 0; i < kCount; ++i) {
        records[i] = Describe(alarms[i], now);
    }
    esp_lv_adapter_unlock();
    return true;
}

deskbot_clock_alarm_result_t alarm_sleep_24h_add(int32_t hour, int32_t minute, bool once,
                                               int* index, deskbot_clock_alarm_info_t* info) {
    if (hour < 0 || hour > 23 || minute < 0 || minute > 59 || !index || !info) {
        return CLOCK_ALARM_INVALID;
    }
    if (esp_lv_adapter_lock(-1) != ESP_OK) return CLOCK_ALARM_UNAVAILABLE;
    const auto now = time(nullptr);
    const int at = hour * 60 + minute;
    int available = -1;
    for (int i = 0; i < kCount; ++i) {
        const auto& record = alarms[i];
        // A repeated request returns the existing alarm, including any snooze.
        if (record.enabled && record.minute == at && record.once == once) {
            *index = i;
            *info = Describe(record, now);
            esp_lv_adapter_unlock();
            return CLOCK_ALARM_OK;
        }
        if (available < 0 && !record.Active() && !alarm_time_up_clock_pending(i)) available = i;
    }
    auto result = CLOCK_ALARM_FULL;
    if (available >= 0) {
        if (Edit(available, at, true, once, now)) {
            *index = available;
            *info = Describe(alarms[available], now);
            result = CLOCK_ALARM_OK;
        } else {
            result = CLOCK_ALARM_SAVE_FAILED;
        }
    }
    esp_lv_adapter_unlock();
    return result;
}

deskbot_clock_alarm_result_t alarm_sleep_24h_update(int index, int32_t hour, int32_t minute,
                                                  deskbot_clock_repeat_t repeat,
                                                  deskbot_clock_alarm_info_t* info) {
    if (index < 0 || index >= kCount || hour < -1 || hour > 23 || minute < -1 || minute > 59 ||
        repeat < CLOCK_ALARM_KEEP || repeat > CLOCK_ALARM_ONCE || !info) {
        return CLOCK_ALARM_INVALID;
    }
    if (esp_lv_adapter_lock(-1) != ESP_OK) return CLOCK_ALARM_UNAVAILABLE;
    auto result = CLOCK_ALARM_INACTIVE;
    const auto& record = alarms[index];
    if (record.Active()) {
        const auto now = time(nullptr);
        const int at = (hour < 0 ? record.minute / 60 : hour) * 60 +
            (minute < 0 ? record.minute % 60 : minute);
        const bool once = repeat == CLOCK_ALARM_KEEP ? record.once : repeat == CLOCK_ALARM_ONCE;
        const bool saved = at == record.minute ? ChangeRepeat(index, once, now)
                                              : Edit(index, at, true, once, now);
        result = saved ? CLOCK_ALARM_OK : CLOCK_ALARM_SAVE_FAILED;
        if (saved) *info = Describe(record, now);
    }
    esp_lv_adapter_unlock();
    return result;
}

bool alarm_sleep_24h_cancel(int index) {
    if (index < -1 || index >= kCount || esp_lv_adapter_lock(-1) != ESP_OK) return false;
    const auto previous = alarms;
    for (int i = 0; i < kCount; ++i) {
        auto& record = alarms[i];
        if (index < 0 || index == i) record.Edit(record.minute, false, record.once, 0);
    }
    const bool saved = Save();
    if (saved) {
        alarm_time_up_cancel_clock(index);
        adjust.Cancel();
        draft = -1;
        Update();
    } else {
        alarms = previous;
    }
    esp_lv_adapter_unlock();
    return saved;
}

bool alarm_sleep_24h_snooze(int index) {
    if (index < 0 || index >= kCount || esp_lv_adapter_lock(-1) != ESP_OK) return false;
    auto& record = alarms[index];
    const auto original = record.snooze_at;
    const auto now = time(nullptr);
    if (now < deskbot_clock::kValidEpoch) {
        esp_lv_adapter_unlock();
        return false;
    }
    record.snooze_at = now + 60 * deskbot_clock::kSnoozeMinutes;
    const bool saved = Save();
    if (!saved) record.snooze_at = original;
    Update();
    esp_lv_adapter_unlock();
    return saved;
}
