#pragma once

#include "customer_ui/clock_state.h"
#include <cinttypes>
#include <cstdio>
#include <cstring>

namespace deskbot_focus {
using deskbot_clock::Countdown;
using deskbot_clock::Phase;

enum class Action { Read, Start, Pause, Resume, Cancel };
enum class Feedback { None, Pending, Presented, Skipped };
struct Command {
    Action action = Action::Read;
    uint32_t round = 0, revision = 0, minutes = 0;
    char tag[17]{};
};
struct Receipt {
    char tag[17]{};
    Feedback feedback = Feedback::None;
    uint32_t round = 0;
};
struct Reply {
    const char* result = "busy";
    const char* phase = "ready";
    uint32_t round = 0, revision = 0, minutes = 0, remaining_ms = 0, completed = 0;
    Receipt receipt{};
};
using Provider = bool (*)(const Command&, Reply&);
bool Handle(const Command& cmd, Reply& reply);

inline bool Operation(const char* op) { return !std::strncmp(op, "focus.", 6); }

inline bool Number(const char*& s, uint32_t& value, char end) {
    if (*s < '0' || *s > '9' || (*s == '0' && s[1] != end)) return false;
    uint32_t v = 0;
    while (*s >= '0' && *s <= '9') {
        const uint32_t digit = *s++ - '0';
        if (v > (UINT32_MAX - digit) / 10) return false;
        v = v * 10 + digit;
    }
    if (*s != end) return false;
    value = v;
    if (end) ++s;
    return true;
}

inline bool Parse(const char* op, Command& c) {
    c = {};
    if (!Operation(op)) return false;
    const char* s = op + 6;
    if (!std::strcmp(s, "read")) return true;
    if (!std::strncmp(s, "start:", 6)) { c.action = Action::Start; s += 6; }
    else if (!std::strncmp(s, "pause:", 6)) { c.action = Action::Pause; s += 6; }
    else if (!std::strncmp(s, "resume:", 7)) { c.action = Action::Resume; s += 7; }
    else if (!std::strncmp(s, "cancel:", 7)) { c.action = Action::Cancel; s += 7; }
    else return false;
    if (!Number(s, c.round, ':') || !Number(s, c.revision, ':')) return false;
    for (unsigned i = 0; i < 16; ++i) {
        if (!((*s >= '0' && *s <= '9') || (*s >= 'a' && *s <= 'f'))) return false;
        c.tag[i] = *s++;
    }
    if (c.action != Action::Start) return !*s;
    if (*s != ':') return false;
    ++s;
    return Number(s, c.minutes, 0) && c.minutes && c.minutes <= 60;
}

// Compare-and-set is checked even after the USB lease is renewed. Requests
// from a previous boot are rejected by the outer Studio session.
inline const char* Apply(Countdown& clock, const Command& cmd, uint32_t now, Receipt& last, bool can_present,
                         int preset_minutes = 0) {
    if (cmd.action == Action::Read) return "ok";
    if (clock.round != cmd.round || clock.revision != cmd.revision) return "stale";
    if (cmd.action == Action::Start) {
        if (clock.phase == Phase::Running || clock.phase == Phase::Paused) return "active";
        if (!can_present) return "busy";
        clock.Prepare(cmd.minutes);
        clock.Start(now);
        last.feedback = Feedback::Pending;
    } else if (cmd.action == Action::Pause && clock.phase == Phase::Running) {
        clock.Pause(now);
    } else if (cmd.action == Action::Resume && clock.phase == Phase::Paused) {
        clock.Start(now);
    } else if (cmd.action == Action::Cancel && (clock.phase == Phase::Running || clock.phase == Phase::Paused)) {
        clock.Prepare(preset_minutes > 0 ? preset_minutes : static_cast<int>(clock.duration / 60000));
    } else return "stale";
    std::memcpy(last.tag, cmd.tag, sizeof(last.tag));
    last.round = clock.round;
    if (cmd.action != Action::Start) last.feedback = Feedback::None;
    return "applied";
}

inline void Snapshot(const Countdown& clock, const Receipt& last, uint32_t now, Reply& row) {
    row.phase = clock.phase == Phase::Running ? "running" : clock.phase == Phase::Paused ? "paused" :
        clock.phase == Phase::Done && clock.round && clock.completed == clock.round ? "finished" : "ready";
    row.round = clock.round;
    row.revision = clock.revision;
    row.minutes = clock.duration / 60000;
    row.remaining_ms = clock.phase == Phase::Running || clock.phase == Phase::Paused ? clock.Remaining(now) : 0;
    row.completed = clock.completed;
    row.receipt = clock.round == last.round ? last : Receipt{};
}

inline bool Format(const Reply& r, const char* request, const char* target, const char* boot, const char* session,
                   uint32_t sequence, char* output, size_t capacity) {
    static constexpr const char* responses[] = {"none", "pending", "presented", "skipped"};
    const int n = std::snprintf(output, capacity,
        "{\"schema\":\"ulemii.focus/v1\",\"request_id\":\"%s\",\"target_id\":\"%s\","
        "\"boot_id\":\"%s\",\"session_id\":\"%s\",\"sequence\":%" PRIu32 ","
        "\"result\":\"%s\",\"phase\":\"%s\",\"round\":%" PRIu32 ",\"revision\":%" PRIu32 ","
        "\"minutes\":%" PRIu32 ",\"remaining_ms\":%" PRIu32 ",\"completed\":%" PRIu32 ","
        "\"tag\":\"%s\",\"feedback\":\"%s\"}",
        request, target, boot, session, sequence, r.result, r.phase, r.round, r.revision, r.minutes,
        r.remaining_ms, r.completed, r.receipt.tag, responses[static_cast<unsigned>(r.receipt.feedback)]);
    return n > 0 && static_cast<size_t>(n) < capacity;
}
} // namespace deskbot_focus
