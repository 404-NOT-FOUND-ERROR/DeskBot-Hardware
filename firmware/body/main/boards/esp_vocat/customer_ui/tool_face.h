#pragma once

#include "deskbot_display_menu_layout.h"
#include "lvgl.h"

LV_FONT_DECLARE(font_puhui_14_1);

namespace deskbot_tool_face {

inline lv_obj_t* Label(lv_obj_t* parent, const char* text, unsigned color,
                       const lv_font_t* font = &font_puhui_14_1) {
    auto* label = lv_label_create(parent);
    lv_obj_set_style_text_font(label, font, 0);
    lv_obj_set_style_text_color(label, lv_color_hex(color), 0);
    lv_obj_set_style_text_align(label, LV_TEXT_ALIGN_CENTER, 0);
    lv_label_set_text(label, text);
    return label;
}

inline void Title(lv_obj_t* page, const char* text, unsigned accent) {
    lv_obj_align(Label(page, text, accent), LV_ALIGN_TOP_MID, 0, DESKBOT_TOOL_TITLE_Y);
}

template <unsigned Size>
constexpr lv_image_dsc_t Art(const unsigned char (&pixels)[Size], unsigned width, unsigned height,
                             lv_color_format_t format) {
    return {.header = {.magic = LV_IMAGE_HEADER_MAGIC, .cf = format,
                       .w = width, .h = height, .stride = width * 2},
            .data_size = Size, .data = pixels};
}

inline lv_obj_t* Image(lv_obj_t* parent, const lv_image_dsc_t* art) {
    auto* image = lv_image_create(parent);
    lv_image_set_src(image, art);
    lv_obj_remove_flag(image, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_remove_flag(image, LV_OBJ_FLAG_SCROLLABLE);
    return image;
}

inline void IllustratedTitle(lv_obj_t* page, const deskbot_tool_scene::Object& spec, unsigned color,
                             const lv_image_dsc_t* icon) {
    auto* label = Label(page, spec.text, color);
    lv_obj_update_layout(label);
    constexpr int gap = DESKBOT_TOOL_CLOCK_TITLE_GAP;
    const int left = spec.x + (spec.w - lv_obj_get_width(label) - icon->header.w - gap) / 2;
    const int y = spec.y;
    lv_obj_set_pos(Image(page, icon), left, y);
    lv_obj_set_pos(label, left + icon->header.w + gap, y + (icon->header.h - lv_obj_get_height(label)) / 2);
}

inline void Place(lv_obj_t* object, const deskbot_tool_scene::Object& spec) {
    lv_obj_set_pos(object, spec.x, spec.y);
    lv_obj_set_size(object, spec.w, spec.h);
}

void Background(lv_obj_t* page, BackgroundKind kind);
void PreloadBackgrounds(lv_obj_t* parent);

inline void Surface(lv_obj_t* page, unsigned color = DESKBOT_TOOL_SURFACE) {
    lv_obj_remove_style_all(page);
    lv_obj_set_size(page, DESKBOT_DISPLAY_SCREEN_WIDTH, DESKBOT_DISPLAY_SCREEN_HEIGHT);
    lv_obj_set_style_bg_color(page, lv_color_hex(color), 0);
    lv_obj_set_style_bg_opa(page, LV_OPA_COVER, 0);
    lv_obj_remove_flag(page, LV_OBJ_FLAG_SCROLLABLE);
}

inline void Pill(lv_obj_t* button, unsigned fill) {
    // Round tool pages create their widgets serially under the LVGL lock.
    static lv_style_t shape, pressed;
    static bool initialized = false;
    if (!initialized) {
        lv_style_init(&shape);
        lv_style_set_bg_opa(&shape, LV_OPA_COVER);
        lv_style_set_radius(&shape, LV_RADIUS_CIRCLE);
        lv_style_init(&pressed);
        lv_style_set_opa(&pressed, DESKBOT_TOOL_PILL_PRESSED_OPACITY);
        initialized = true;
    }
    lv_obj_remove_style_all(button);
    lv_obj_add_style(button, &shape, LV_PART_MAIN);
    lv_obj_add_style(button, &pressed, LV_STATE_PRESSED);
    lv_obj_set_style_bg_color(button, lv_color_hex(fill), 0);
    lv_obj_remove_flag(button, LV_OBJ_FLAG_SCROLLABLE);
}

}  // namespace deskbot_tool_face
