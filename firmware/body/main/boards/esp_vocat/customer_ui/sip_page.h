#pragma once

#include "lvgl.h"

namespace deskbot_sip {
lv_obj_t* CreatePage(lv_obj_t* parent);
void SetPageVisible(lv_obj_t* page, bool active);
}  // namespace deskbot_sip
