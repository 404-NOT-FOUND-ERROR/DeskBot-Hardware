#pragma once

#include "lvgl.h"

namespace deskbot_shell {
lv_obj_t* CreatePage(lv_obj_t* parent);
void SetPageVisible(lv_obj_t* page, bool visible);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
enum class View { Home, Live, Archive, Count };
bool Showing(View view);
#endif
}
