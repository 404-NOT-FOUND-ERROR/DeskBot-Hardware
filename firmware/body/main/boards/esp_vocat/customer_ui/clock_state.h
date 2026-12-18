#pragma once

#include <algorithm>
#include <array>
#include <cstdint>

namespace deskbot_clock {

enum class Phase { Ready, Running, Paused, Done };

// Unsigned tick subtraction is valid across wrap for all supported durations.
class Countdown {
public:
    Phase phase = Phase::Ready;
    uint32_t Remaining(uint32_t now) const {
        if (phase != Phase::Running) return remaining_;
        return remaining_ - std::min(remaining_, now - started_);
    }
    void Prepare(int minutes) {
        remaining_ = uint32_t(minutes) * 60000;
        phase = Phase::Ready;
    }
    void Start(uint32_t now) {
        if (phase == Phase::Running || !remaining_) return;
        started_ = now;
        phase = Phase::Running;
    }
    void Pause(uint32_t now) {
        if (phase != Phase::Running) return;
        remaining_ = Remaining(now);
        phase = Phase::Paused;
    }
    bool FinishIfDue(uint32_t now) {
        if (phase != Phase::Running || Remaining(now)) return false;
        Clear();
        return true;
    }
    void Clear() {
        remaining_ = 0;
        phase = Phase::Done;
    }
private:
    uint32_t remaining_ = 0;
    uint32_t started_ = 0;
};

inline constexpr int kAlarmCount = 2;
inline constexpr int kMinutesPerDay = 1440;
inline constexpr int kSnoozeMinutes = 5;
inline constexpr int64_t kValidEpoch = 1704067200; // 2024-01-01 UTC.
enum class Due { None, Scheduled, Snoozed };

struct Alarm {
    int minute;
    bool enabled = false;
    bool once = false;
    int last_day = -1;
    int64_t next_at = 0;
    int64_t snooze_at = 0;

    void Edit(int at, bool armed, bool single, int64_t next) {
        minute = at;
        enabled = armed;
        once = single;
        next_at = armed && single ? next : 0;
        snooze_at = 0;
        last_day = -1;
    }

    bool Active() const { return enabled || snooze_at != 0; }

    Due Poll(int64_t now, int day, int local_minute) {
        if (now < kValidEpoch) return Due::None;
        const bool snoozed = snooze_at && now >= snooze_at;
        const bool scheduled = enabled && (once ? next_at && now >= next_at :
                                           minute == local_minute && day != last_day);
        if (scheduled) {
            last_day = day;
            if (once) {
                enabled = false;
                next_at = 0;
            }
        }
        if (snoozed) snooze_at = 0;
        if (snoozed) return Due::Snoozed;
        return scheduled ? Due::Scheduled : Due::None;
    }
};

}  // namespace deskbot_clock
