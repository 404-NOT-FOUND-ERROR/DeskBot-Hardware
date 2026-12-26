#pragma once

#include "expression_emote.h"

namespace deskbot_battery {
// Assets stay mounted for the lifetime of the display. Each widget keeps a
// pointer to its descriptor, so the descriptors belong to the display too.
class Indicator {
public:
    void Refresh(emote_handle_t handle);  // caller holds the Emote lock
private:
    gfx_image_dsc_t frame_{}, bolt_{};
    int level_ = -2;
    bool charging_ = false;
};
}  // namespace deskbot_battery
