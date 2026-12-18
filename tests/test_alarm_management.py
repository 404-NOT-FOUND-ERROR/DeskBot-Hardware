import importlib.util
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "firmware/body/main/boards/esp_vocat"
UI = BOARD / "customer_ui"


def functions(filename, *signatures):
    source = (UI / filename).read_text("utf-8")
    bodies = []
    for signature in signatures:
        start = source.index(signature)
        end = source.index("{", start) + 1
        depth = 1
        while depth:
            depth += (source[end] == "{") - (source[end] == "}")
            end += 1
        bodies.append(source[start:end])
    return "\n".join(bodies) + "\n"


class AlarmTests(unittest.TestCase):
    def compile_and_run(self, source, name):
        spec = importlib.util.spec_from_file_location("compiler", ROOT / "scripts/test-expression-e1-26-cpp.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        command, kind = helper.find_compiler()
        folder = ROOT / "tmp/alarm-management-cpp"
        folder.mkdir(parents=True, exist_ok=True)
        cc = folder / (name + ".cc")
        exe = folder / (name + ".exe")
        cc.write_text(source, encoding="utf-8")
        result = subprocess.run(command + (["c++"] if kind == "zig-c++" else []) + [
            "-std=c++17", "-UNDEBUG", "-I", str(UI), str(cc), "-o", str(exe),
        ], capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(subprocess.run([str(exe)], timeout=10).returncode, 0)

    def test_timer_arcs_are_symmetric_and_fit_lvgl_angle_range(self):
        harness = r'''
#include <cassert>
#include <algorithm>
constexpr int DESKBOT_TOOL_CLOCK_MAX_MINUTES = 60;
constexpr int DESKBOT_TOOL_CLOCK_HALF_ANGLE = 134;
struct lv_obj_t { int start, end; };
void lv_arc_set_angles(lv_obj_t* arc, int start, int end) {
    arc->start = start;
    arc->end = end;
}
'''
        harness += functions("clock_face.cc", "int TimerMinutesAt(", "void SetProgress(")
        harness += r'''
int main() {
    assert(TimerMinutesAt(0) == 1);
    assert(TimerMinutesAt(67) == 30 && TimerMinutesAt(360 - 67) == 30);
    assert(TimerMinutesAt(134) == 60 && TimerMinutesAt(180) == 60);
    lv_obj_t arc{};
    SetProgress(&arc, -67, 67);
    assert(arc.start == 67 && arc.end == 201);
    SetProgress(&arc, -134, 134);
    assert(arc.start == 0 && arc.end == 268);
    SetProgress(&arc, 0, 360);
    assert(arc.start == 0 && arc.end == 360);
}
'''
        self.compile_and_run(harness, "clock-arc")

    def test_monotonic_timer_pauses_wraps_and_only_rings_once(self):
        harness = r'''
#include <cassert>
#include "clock_state.h"
using deskbot_clock::Phase;
deskbot_clock::Countdown countdown;
struct lv_timer_t {};
uint32_t now = UINT32_MAX - 500;
uint32_t lv_tick_get() { return now; }
int rings = 0;
void alarm_time_up_queue_timer() { ++rings; }
bool has_draft = false;
int rendered_seconds = -1;
void Update(uint32_t) {}  // The countdown runs without a visible page.
'''
        harness += functions("alarm_pomodoro.cc", "int Seconds(", "void Tick(")
        harness += r'''
int main() {
    countdown.Prepare(1);
    assert(Seconds(now) == 60 && countdown.phase == Phase::Ready);
    countdown.Start(now);
    now += 1000;
    Tick(nullptr);
    assert(Seconds(now) == 59 && rings == 0);
    countdown.Pause(now);
    now += 5000;
    Tick(nullptr);
    assert(Seconds(now) == 59 && countdown.phase == Phase::Paused);
    countdown.Start(now);
    now += 59000;
    Tick(nullptr);
    Tick(nullptr);
    assert(countdown.phase == Phase::Done && Seconds(now) == 0 && rings == 1);
    countdown.Prepare(25);
    countdown.Start(now);
    countdown.Clear();
    now += 1500000;
    Tick(nullptr);
    assert(rings == 1);
}
'''
        self.compile_and_run(harness, "clock-timer")

    def test_schedules_are_independent_and_snooze_preserves_daily_time(self):
        self.compile_and_run(r'''
#include <cassert>
#include "clock_state.h"
using namespace deskbot_clock;
int main() {
    constexpr auto now = kValidEpoch + 3600;
    Alarm daily{480}, once{750, false, true};
    assert(!daily.Active() && !once.Active());
    assert(daily.Poll(now, 1, 480) == Due::None);
    daily.Edit(480, true, false, 0);
    once.Edit(480, true, true, now);
    assert(daily.Poll(0, 1, 480) == Due::None);
    assert(daily.Poll(now, 1, 480) == Due::Scheduled);
    assert(once.Poll(now, 1, 480) == Due::Scheduled);
    assert(daily.Active() && !once.Active());
    assert(daily.Poll(now + 1, 1, 480) == Due::None);
    daily.snooze_at = now + 300;
    assert(daily.Poll(now + 299, 1, 484) == Due::None);
    assert(daily.Poll(now + 300, 1, 485) == Due::Snoozed);
    assert(daily.minute == 480 && daily.Active() && once.minute == 480);
    assert(daily.Poll(now + 301, 1, 485) == Due::None);
    assert(daily.Poll(now + 86400, 2, 480) == Due::Scheduled);
    once.snooze_at = now + 86400 + 300;
    once.Edit(once.minute, false, once.once, 0);
    assert(!once.Active() && once.Poll(now + 86400 + 300, 2, 485) == Due::None);
}
''', "clock-schedules")

    def test_reminder_queue_cancel_and_snooze_dispatch(self):
        harness = r'''
#include <array>
#include <cassert>
#include "clock_state.h"
using namespace deskbot_clock;
struct lv_event_t {};
constexpr int kTimer = kAlarmCount;
struct Reminder {
    int index = -1;
    int minute = 0;
    bool snoozed = false;
};
std::array<Reminder, kAlarmCount + 1> queue{};
std::size_t length = 0;
Reminder current;
void ShowNext() {
    current = length ? queue[0] : Reminder{};
    if (!length) return;
    for (std::size_t i = 1; i < length; ++i) queue[i - 1] = queue[i];
    --length;
}
int timer = 0, snoozed_clock = -1;
bool saved = true;
int* status = nullptr;
namespace face { void SetText(int*, const char*) { assert(!saved); } }
void alarm_pomodoro_start_minutes(int minutes) { timer = minutes; }
bool alarm_sleep_24h_snooze(int index) { snoozed_clock = index; return saved; }
'''
        harness += functions("alarm_end.cc", "void Enqueue(", "void Cancel(", "void Stop(", "void Snooze(")
        harness += r'''
int main() {
    Enqueue({0, 480, false});
    Enqueue({1, 480, false});
    Enqueue({1, 480, false});
    Enqueue({kTimer, 0, false});
    assert(current.index == 0 && length == 2);
    Stop(nullptr);
    assert(current.index == 1 && length == 1);
    saved = false;
    Snooze(nullptr);
    assert(snoozed_clock == 1 && current.index == 1 && length == 1);
    saved = true;
    Snooze(nullptr);
    assert(snoozed_clock == 1 && current.index == kTimer && length == 0);
    Enqueue({1, 485, true});
    Cancel(-1, true);
    assert(current.index == kTimer && length == 0);
    Snooze(nullptr);
    assert(timer == kSnoozeMinutes && current.index == -1);
    Enqueue({1, 490, false});
    Enqueue({0, 500, false});
    Cancel(1, false);
    assert(current.index == 0);
    Cancel(-1, true);
    assert(current.index == -1 && length == 0);
}
'''
        self.compile_and_run(harness, "clock-reminders")

    def test_voice_tools_read_and_cancel_the_current_records(self):
        tools = (BOARD / "dev_tools.cc").read_text("utf-8")
        clock = (UI / "alarm_sleep_24h.cc").read_text("utf-8")
        for text in ("self.alarm.list", "self.alarm.set", "self.alarm.update", "self.alarm.cancel",
                     "alarm_sleep_24h_list(records)", "alarm_sleep_24h_add(",
                     "alarm_sleep_24h_update(", "alarm_get_pomodoro_state(",
                     "alarm_cancel(properties"):
            self.assertIn(text, tools)
        for text in ('nvs_set_blob(handle, "clock_records"', 'legacy.GetInt("schema", 0)',
                     'legacy.GetBool("enabled", false)', "record.Poll(now, day, minute)"):
            self.assertIn(text, clock)
        harness = r'''
#include <cassert>
#include <cstring>
int canceled = -2;
int timer = 0;
bool save = true;
bool alarm_sleep_24h_cancel(int index) { canceled = index; return save; }
void alarm_pomodoro_reset_to_zero() { ++timer; }
'''
        harness += functions("alarm_manager.cc", "bool alarm_cancel(")
        harness += r'''
int main() {
    assert(!alarm_cancel(nullptr) && !alarm_cancel("unknown"));
    assert(alarm_cancel("sleep") && canceled == 0 && timer == 0);
    assert(alarm_cancel("sleep2") && canceled == 1 && timer == 0);
    assert(alarm_cancel("pomodoro") && canceled == 1 && timer == 1);
    assert(alarm_cancel("all") && canceled == -1 && timer == 2);
    save = false;
    assert(!alarm_cancel("sleep2") && timer == 2);
}
'''
        self.compile_and_run(harness, "clock-voice-cancel")

    def test_voice_alarm_scheduling_and_mode_edits(self):
        harness = r'''
#include <cassert>
#include <array>
#include <ctime>
#include "clock_state.h"
#ifdef _WIN32
static std::tm* localtime_r(const std::time_t* value, std::tm* output) {
    const auto* local = std::localtime(value);
    if (!local) return nullptr;
    *output = *local;
    return output;
}
#endif
struct lv_obj_t;
'''
        harness += (UI / "alarm_sleep_24h.h").read_text("utf-8").replace('#include "lvgl.h"', '')
        harness += r'''
using deskbot_clock::Alarm;
constexpr int kCount = DESKBOT_CLOCK_ALARM_COUNT;
std::array<Alarm, kCount> alarms{{{480}, {750, false, true}}};
std::time_t LocalTime(int year, int month, int day, int hour, int minute, int second = 0) {
    std::tm local{};
    local.tm_year = year - 1900;
    local.tm_mon = month - 1;
    local.tm_mday = day;
    local.tm_hour = hour;
    local.tm_min = minute;
    local.tm_sec = second;
    local.tm_isdst = -1;
    return std::mktime(&local);
}
std::time_t clock_now = LocalTime(2026, 12, 18, 15, 0, 10);
std::time_t TestTime(std::time_t*) { return clock_now; }
#define time(value) TestTime(value)
struct lv_event_t { void* user_data; };
void* lv_event_get_user_data(lv_event_t* event) { return event->user_data; }
bool locked = false, save_ok = true, pending[kCount]{};
int writes = 0, selected = 0, draft = -1;
bool visible = false;
void* status = nullptr;
struct { void Cancel() {} } adjust;
namespace face { void SetText(void*, const char*) {} }
constexpr int ESP_OK = 0;
int esp_lv_adapter_lock(int) { assert(!locked); locked = true; return ESP_OK; }
void esp_lv_adapter_unlock() { assert(locked); locked = false; }
bool Save() { assert(locked); ++writes; return save_ok; }
void Update() { assert(locked); }
void alarm_time_up_cancel_clock(int index) { pending[index] = false; }
bool alarm_time_up_clock_pending(int index) { assert(locked); return pending[index]; }
'''
        harness += functions(
            "alarm_sleep_24h.cc",
            "int LocalDay(", "int64_t NextAt(", "deskbot_clock_alarm_info_t Describe(",
            "bool Commit(", "bool Edit(", "bool ChangeRepeat(", "void Repeat(",
            "bool alarm_sleep_24h_list(",
            "deskbot_clock_alarm_result_t alarm_sleep_24h_add(",
            "deskbot_clock_alarm_result_t alarm_sleep_24h_update(",
        )
        harness += r'''
int main() {
    const auto now = clock_now;
    assert(NextAt(now, 16 * 60) == LocalTime(2026, 12, 18, 16, 0));
    assert(NextAt(now, 14 * 60) == LocalTime(2026, 12, 19, 14, 0));
    assert(NextAt(now, 15 * 60) == LocalTime(2026, 12, 19, 15, 0));
    assert(NextAt(LocalTime(2026, 12, 31, 23, 59), 0) == LocalTime(2027, 1, 1, 0, 0));

    int index = -1;
    deskbot_clock_alarm_info_t answer{};
    assert(alarm_sleep_24h_add(14, 0, true, &index, &answer) == CLOCK_ALARM_OK);
    assert(index == 0 && answer.once && answer.next_at == LocalTime(2026, 12, 19, 14, 0));
    assert(alarm_sleep_24h_add(14, 0, true, &index, &answer) == CLOCK_ALARM_OK);
    assert(index == 0 && writes == 1);
    assert(alarm_sleep_24h_add(16, 0, false, &index, &answer) == CLOCK_ALARM_OK);
    assert(index == 1 && !answer.once && answer.next_at == LocalTime(2026, 12, 18, 16, 0));
    assert(alarm_sleep_24h_add(17, 0, true, &index, &answer) == CLOCK_ALARM_FULL && writes == 2);

    alarms[0].snooze_at = now + 300;
    assert(alarm_sleep_24h_update(0, -1, -1, CLOCK_ALARM_DAILY, &answer) == CLOCK_ALARM_OK);
    assert(!answer.once && answer.hour == 14 && answer.snoozed && answer.next_is_snooze);
    assert(answer.next_at == now + 300 && alarms[0].next_at == 0);
    assert(alarm_sleep_24h_update(0, -1, -1, CLOCK_ALARM_ONCE, &answer) == CLOCK_ALARM_OK);
    assert(answer.once && answer.next_is_snooze && alarms[0].next_at == LocalTime(2026, 12, 19, 14, 0));
    assert(esp_lv_adapter_lock(-1) == ESP_OK);
    lv_event_t daily_button{nullptr};
    Repeat(&daily_button);
    esp_lv_adapter_unlock();
    assert(!alarms[0].once && alarms[0].minute == 14 * 60 && alarms[0].snooze_at == now + 300);
    assert(alarm_sleep_24h_update(0, -1, -1, CLOCK_ALARM_ONCE, &answer) == CLOCK_ALARM_OK);
    assert(answer.once && answer.next_is_snooze);
    assert(alarm_sleep_24h_update(0, 17, 10, CLOCK_ALARM_KEEP, &answer) == CLOCK_ALARM_OK);
    assert(answer.once && !answer.snoozed && answer.next_at == LocalTime(2026, 12, 18, 17, 10));
    assert(alarms[1].enabled && !alarms[1].once && alarms[1].minute == 16 * 60);

    save_ok = false;
    assert(alarm_sleep_24h_update(0, 18, 0, CLOCK_ALARM_DAILY, &answer) == CLOCK_ALARM_SAVE_FAILED);
    assert(alarms[0].once && alarms[0].minute == 17 * 60 + 10 && !locked);
    save_ok = true;
    clock_now = LocalTime(2026, 12, 18, 17, 10);
    assert(alarms[0].Poll(clock_now, 123, 17 * 60 + 10) == deskbot_clock::Due::Scheduled);
    assert(!alarms[0].enabled);
    pending[0] = true;
    assert(alarm_sleep_24h_add(18, 0, true, &index, &answer) == CLOCK_ALARM_FULL);
    pending[0] = false;
    assert(alarm_sleep_24h_add(18, 0, true, &index, &answer) == CLOCK_ALARM_OK && index == 0);

    deskbot_clock_alarm_info_t listed[kCount]{};
    assert(alarm_sleep_24h_list(listed));
    assert(listed[0].next_at == LocalTime(2026, 12, 18, 18, 0));
    assert(listed[1].next_at == LocalTime(2026, 12, 19, 16, 0));
    clock_now = 0;
    assert(alarm_sleep_24h_list(listed));
    assert(listed[0].enabled && listed[0].next_at == 0);
}
'''
        self.compile_and_run(harness, "clock-voice-schedule")


if __name__ == "__main__":
    unittest.main()
