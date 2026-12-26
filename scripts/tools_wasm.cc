// Browser inputs use the same decision functions as the board.
#include "interaction_policy.h"
#include "../firmware/body/main/boards/esp_vocat/battery_state.h"
#include "clock_state.h"
#include "sip_counter.h"
#include <optional>

namespace {
deskbot_clock::Countdown countdown;
auto alarms = deskbot_clock::kDefaultAlarms;
std::optional<deskbot_sip::Counter> counter;
using deskbot_sip::Action;
}

#define EXPORT(name) extern "C" __attribute__((export_name(#name)))
EXPORT(interaction) int interaction(unsigned event, uint32_t idle, uint32_t currentIdle,
                                    uint32_t page, uint32_t elapsed, bool active, bool sending) {
    using namespace deskbot_interaction;
    if (event > static_cast<unsigned>(Event::Reminder)) return static_cast<int>(deskbot_interaction::Action::Cancel);
    const auto input = static_cast<Event>(event);
    const Ticket issued{0, 1, idle, input != Event::Reminder};
    const Ticket now{elapsed, page, currentIdle, issued.home};
    if (sending) return StillOwned(input, issued, now, active);
    return static_cast<int>(Decide(input, issued, now, active));
}

EXPORT(battery) int battery(int level, int ma, unsigned flags, uint32_t ageMs) {
    using namespace deskbot_battery;
    if (level < 0 || level > 100) return -1;
    const auto sample = Decode(kDeviceId, 3800, flags, ma, level, 0);
    if (!sample.Fresh(int64_t(ageMs) * 1000)) return -1;
    return sample.charging ? 1 : 0;
}

EXPORT(timerPrepare) void timerPrepare(int minutes) { countdown.Prepare(minutes); }
EXPORT(timerPhase) int timerPhase() { return static_cast<int>(countdown.phase); }
EXPORT(timerRemaining) uint32_t timerRemaining(uint32_t now) { return countdown.Remaining(now); }
EXPORT(timerControl) bool timerControl(uint32_t now, int minutes, bool reset) {
    return countdown.Control(now, minutes, reset);
}
EXPORT(timerDue) bool timerDue(uint32_t now) { return countdown.FinishIfDue(now); }
EXPORT(timerSnooze) void timerSnooze(uint32_t now) {
    countdown.Prepare(deskbot_clock::kSnoozeMinutes);
    countdown.Start(now);
}

// Seconds since the epoch fit exactly in Number. The firmware stores int64_t.
EXPORT(validTime) bool validTime(double now) { return now >= deskbot_clock::kValidEpoch; }
EXPORT(nextDay) bool nextDay(int minute, int current, int day, int lastDay, bool allowCurrent) {
    return deskbot_clock::NextDay(minute, current, day, lastDay, allowCurrent);
}
EXPORT(alarmCount) int alarmCount() { return alarms.size(); }
EXPORT(alarmMinute) int alarmMinute(unsigned i) { return alarms[i].minute; }
EXPORT(alarmEnabled) bool alarmEnabled(unsigned i) { return alarms[i].enabled; }
EXPORT(alarmOnce) bool alarmOnce(unsigned i) { return alarms[i].once; }
EXPORT(alarmActive) bool alarmActive(unsigned i) { return alarms[i].Active(); }
EXPORT(alarmNext) double alarmNext(unsigned i) { return alarms[i].next_at; }
EXPORT(alarmLater) double alarmLater(unsigned i) { return alarms[i].snooze_at; }
EXPORT(alarmLastDay) int alarmLastDay(unsigned i) { return alarms[i].last_day; }
EXPORT(alarmEdit) void alarmEdit(unsigned i, int minute, bool enabled, double next) {
    alarms[i].Edit(minute, enabled, alarms[i].once, next);
}
EXPORT(alarmRepeat) void alarmRepeat(unsigned i, bool once, double next) {
    alarms[i].ChangeRepeat(once, next);
}
EXPORT(alarmSnooze) bool alarmSnooze(unsigned i, double now) { return alarms[i].Snooze(now); }
EXPORT(alarmPoll) int alarmPoll(unsigned i, double now, int day, int minute, double next) {
    auto& alarm = alarms[i];
    if (validTime(now) && alarm.enabled && alarm.once && !alarm.next_at) alarm.next_at = next;
    return static_cast<int>(alarm.Poll(now, day, minute));
}

EXPORT(cupInit) bool cupInit(uint32_t limit, int slop, uint32_t saved) {
    return counter.emplace(limit, slop).Restore(saved);
}
EXPORT(cups) uint32_t cups() { return counter->Cups(); }
EXPORT(cupPress) void cupPress(bool add, int x, int y) {
    counter->Press(add ? Action::Add : Action::Undo, x, y);
}
EXPORT(cupMove) void cupMove(int x, int y) { counter->Move(x, y); }
EXPORT(cupCancel) void cupCancel() { counter->Cancel(); }
EXPORT(cupClick) bool cupClick(bool add, int x, int y) {
    return counter->ShortClick(add ? Action::Add : Action::Undo, x, y);
}
