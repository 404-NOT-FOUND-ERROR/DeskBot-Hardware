#pragma once

#include <cstdint>

namespace deskbot_interaction {
enum class Event : uint8_t { Reaction, Touch, Reminder };
enum class Action : uint8_t { Cancel, React, Wake, Chime, Announce };
constexpr uint32_t kTouchMs = 1500;
constexpr uint32_t kAnnouncementMs = 5000;

// Zero means that this owner is changing or unavailable. A return to the same
// page or to standby is a new revision, even if no frame was drawn in between.
struct Ticket {
    uint32_t at_ms;
    uint32_t page;
    uint32_t idle;
    bool home;
};

constexpr Action Decide(Event event, Ticket issued, Ticket now, bool active = true) {
    if (!active || !issued.page || issued.page != now.page || issued.home != now.home)
        return Action::Cancel;
    const bool same_idle = issued.idle && issued.idle == now.idle;
    const uint32_t age = now.at_ms - issued.at_ms;
    if (event == Event::Reminder) {
        if (now.home) return Action::Cancel;
        return same_idle && age <= kAnnouncementMs ? Action::Announce : Action::Chime;
    }
    if (!now.home || !same_idle || age > kTouchMs) return Action::Cancel;
    return event == Event::Touch ? Action::Wake : Action::React;
}

// Opening the channel itself moves Idle to Connecting. Recheck the page,
// deadline and cancellation after network I/O, before sending a wake word.
constexpr bool StillOwned(Event event, Ticket issued, Ticket now, bool active = true) {
    now.idle = issued.idle;
    const auto action = Decide(event, issued, now, active);
    return action == Action::Wake || action == Action::Announce;
}
}  // namespace deskbot_interaction
