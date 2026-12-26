#pragma once

#include <cstdint>

namespace deskbot_battery {
constexpr uint16_t kDeviceId = 0x0220;
constexpr int64_t kFreshUs = 5'000'000;

struct Sample {
    int64_t at_us = 0;
    int level = -1;
    bool charging = false;
    bool discharging = false;

    bool Fresh(int64_t now) const {
        return level >= 0 && now >= at_us && now - at_us <= kFreshUs;
    }
};

// BQ27220 reports signed current into the cell. External power alone does
// not imply that the battery is accepting charge.
inline Sample Decode(uint16_t id, uint16_t mv, uint16_t flags, int16_t ma,
                     uint16_t soc, int64_t now) {
    constexpr uint16_t present = 1u << 3, discharge = 1u << 0;
    constexpr uint16_t inhibit = 1u << 8, full = 1u << 9;
    if (id != kDeviceId || !(flags & present) || flags == 0xffff ||
        mv < 2000 || mv > 5000 || soc > 100) return {};
    const bool draining = ma < 0 || (flags & discharge);
    return {now, soc, ma > 0 && !draining && !(flags & (inhibit | full)), draining};
}
}  // namespace deskbot_battery
