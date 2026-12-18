#pragma once

#include "lvgl.h"

namespace deskbot_memo {

lv_obj_t* CreatePage(lv_obj_t* parent);
void SetPageVisible(lv_obj_t* page, bool visible);  // With the LVGL lock.
void RefreshVisiblePage();         // From an application event after a save.

}  // namespace deskbot_memo
