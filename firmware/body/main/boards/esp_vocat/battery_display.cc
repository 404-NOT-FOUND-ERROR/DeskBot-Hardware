#include "battery_display.h"
#include "board.h"
#include <cstdio>
#include <cstring>

namespace deskbot_battery {
namespace {
bool Icon(emote_handle_t handle, const char* name, const char* asset,
          gfx_image_dsc_t& descriptor, bool visible) {
    auto* obj = emote_get_obj_by_name(handle, name);
    if (!obj) return false;
    if (visible) {
        icon_data_t* icon = nullptr;
        constexpr auto header = sizeof(gfx_image_header_t);
        if (emote_get_icon_data_by_name(handle, asset, &icon) != ESP_OK ||
            !icon || !icon->data || icon->size <= header) return false;
        std::memcpy(&descriptor.header, icon->data, header);
        descriptor.data = static_cast<const uint8_t*>(icon->data) + header;
        descriptor.data_size = icon->size - header;
        if (gfx_img_set_src(obj, &descriptor) != ESP_OK) return false;
    }
    gfx_obj_set_visible(obj, visible);
    return true;
}
}  // namespace

void Indicator::Refresh(emote_handle_t handle) {
    auto* clock = emote_get_obj_by_name(handle, EMT_DEF_ELEM_CLOCK_LABEL);
    if (!clock || !gfx_obj_get_visible(clock)) return;
    auto* label = emote_get_obj_by_name(handle, EMT_DEF_ELEM_BAT_LEFT_LABEL);
    if (!label) return;

    int level = -1;
    bool charging = false, discharging = false;
    const bool valid = Board::GetInstance().GetBatteryLevel(level, charging, discharging)
                       && level >= 0 && level <= 100;
    if (!valid) { level = -1; charging = false; }
    if (gfx_obj_get_visible(label) && level == level_ && charging == charging_) return;

    // The SDK BAT event maps unknown to 0. Keep its cache empty and use the
    // existing widgets directly, so the clock timer only refreshes the time.
    const bool frame = Icon(handle, EMT_DEF_ELEM_STATUS_ICON, "battery_bg", frame_, valid);
    const bool bolt = Icon(handle, EMT_DEF_ELEM_CHARGE_ICON, "battery_charge", bolt_, charging);
    // Keep the packaged 30 px label and its 12 px Maison font. Even "100"
    // fits inside the frame. The layout belongs to the resource pack.
    char text[5] = "--";
    if (valid) std::snprintf(text, sizeof(text), "%u", static_cast<unsigned>(level));
    gfx_label_set_text(label, text);
    gfx_obj_set_visible(label, true);
    level_ = frame && bolt ? level : -3;
    charging_ = charging;
}
}  // namespace deskbot_battery
