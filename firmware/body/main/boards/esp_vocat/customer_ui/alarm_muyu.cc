/*
 * SPDX-FileCopyrightText: 2024-2025 Espressif Systems (Shanghai) CO LTD
 *
 * SPDX-License-Identifier: CC0-1.0
 */

#define DESKBOT_INCLUDE_WOODFISH_ART
#include "alarm_api.h"
#include "alarm_manager.h"
#include "application.h"
#include "assets/lang_config.h"
#include "clock_face.h"
#include "esp_log.h"
#include "nvs.h"
#include "tool_face.h"
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
#include "studio_display_lab.h"
#endif
#include <cinttypes>
#include <cstdlib>
#include <cstring>
#include <limits>

namespace {
namespace face = deskbot_tool_face;
namespace scene = deskbot_tool_scene;
constexpr char kTag[] = "muyu";
constexpr char kStorage[] = "deskbot_muyu";
constexpr char kCountKey[] = "strikes";
constexpr auto kBody = face::Art(kWoodfishPixels, kWoodfishWidth, kWoodfishHeight, LV_COLOR_FORMAT_RGB565A8);
constexpr auto kMallet = face::Art(kMalletPixels, kMalletWidth, kMalletHeight, LV_COLOR_FORMAT_RGB565A8);
constexpr auto kIcon = face::Art(kWoodfishIconPixels, kWoodfishIconWidth, kWoodfishIconHeight, LV_COLOR_FORMAT_RGB565A8);


lv_obj_t* body;
lv_obj_t* mallet;
lv_obj_t* ripple;
lv_obj_t* count_label;
lv_timer_t* save_timer;
uint32_t count;
lv_point_t press_start;
bool tap_candidate;

void LoadCount() {
    nvs_handle_t handle;
    if (nvs_open(kStorage, NVS_READONLY, &handle) == ESP_OK) {
        nvs_get_u32(handle, kCountKey, &count);
        nvs_close(handle);
    }
}

void SaveCount(lv_timer_t* timer) {
    lv_timer_pause(timer);
    Application::GetInstance().Schedule([value = count] {
        nvs_handle_t handle;
        auto result = nvs_open(kStorage, NVS_READWRITE, &handle);
        if (result == ESP_OK) {
            result = nvs_set_u32(handle, kCountKey, value);
            if (result == ESP_OK) result = nvs_commit(handle);
            nvs_close(handle);
        }
        if (result != ESP_OK) ESP_LOGW(kTag, "Could not save strikes: %s", esp_err_to_name(result));
    });
}

void UpdateCount() {
    lv_label_set_text_fmt(count_label, "%" PRIu32, count);
}

void AnimateStrike(void*, int32_t progress) {
    const int remaining = 256 - progress;
    lv_image_set_rotation(mallet, -remaining * 180 / 256);
    lv_image_set_scale_y(body, 256 - remaining * (256 - DESKBOT_TOOL_WOODFISH_PRESS_SCALE) / 256);
    lv_obj_set_size(ripple, 26 + progress * 88 / 256, 10 + progress * 33 / 256);
    lv_obj_align(ripple, LV_ALIGN_TOP_MID, 0, DESKBOT_TOOL_WOODFISH_PULSE_Y);
    lv_obj_set_style_border_opa(ripple, remaining * LV_OPA_60 / 256, 0);
}
}  // namespace

void muyu_click_event() {
    if (!count_label) return;
    ESP_LOGI(kTag, "Muyu clicked - switching start/pause");
    if (count < std::numeric_limits<uint32_t>::max()) {
        ++count;
        UpdateCount();
        if (save_timer) {
            lv_timer_reset(save_timer);
            lv_timer_resume(save_timer);
        }
    }
    Application::GetInstance().PlaySound(Lang::Sounds::OGG_MUYU);
    lv_anim_t strike;
    lv_anim_init(&strike);
    lv_anim_set_var(&strike, body);
    lv_anim_set_exec_cb(&strike, AnimateStrike);
    lv_anim_set_values(&strike, 0, 256);
    lv_anim_set_duration(&strike, DESKBOT_TOOL_WOODFISH_STRIKE_MS);
    lv_anim_set_path_cb(&strike, lv_anim_path_ease_out);
    lv_anim_start(&strike);
#if defined(DESKBOT_DISPLAY_LAB_ENABLE) && DESKBOT_N32R16_PROFILE
    deskbot_display_lab::PageReady(PAGE_MUYU);
#endif
}

void lvgl_muyu_click() {
    if (esp_lv_adapter_lock(-1) != ESP_OK) return;
    if (const char* current = ui_bridge_get_current_page(); current && strcmp(current, PAGE_MUYU) == 0)
        muyu_click_event();
    esp_lv_adapter_unlock();
}

namespace {
void HandleTap(lv_event_t* event) {
    switch (lv_event_get_code(event)) {
    case LV_EVENT_PRESSED:
        press_start = deskbot_clock_face::Point(event);
        tap_candidate = true;
        lv_anim_delete(body, AnimateStrike);
        AnimateStrike(body, 256);
        lv_image_set_scale_y(body, DESKBOT_TOOL_WOODFISH_PRESS_SCALE);
        break;
    case LV_EVENT_PRESSING: {
        const auto point = deskbot_clock_face::Point(event);
        if (std::abs(point.x - press_start.x) > DESKBOT_TOOL_WOODFISH_TAP_SLOP ||
            std::abs(point.y - press_start.y) > DESKBOT_TOOL_WOODFISH_TAP_SLOP) {
            tap_candidate = false;
            lv_image_set_scale_y(body, 256);
        }
        break;
    }
    case LV_EVENT_PRESS_LOST:
        tap_candidate = false;
        lv_image_set_scale_y(body, 256);
        break;
    case LV_EVENT_RELEASED:
        lv_image_set_scale_y(body, 256);
        break;
    case LV_EVENT_SHORT_CLICKED:
        if (tap_candidate) muyu_click_event();
        tap_candidate = false;
        break;
    default:
        break;
    }
}
}  // namespace

lv_obj_t* alarm_muyu_create_with_parent(lv_obj_t* parent) {
    auto* page = lv_obj_create(parent);
    face::Surface(page);
    face::Background(page, face::BackgroundKind::Woodfish);
    face::IllustratedTitle(page, scene::kWoodfishTitle, DESKBOT_TOOL_FISH, &kIcon);

    ripple = lv_obj_create(page);
    lv_obj_remove_style_all(ripple);
    lv_obj_remove_flag(ripple, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_remove_flag(ripple, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_style_radius(ripple, LV_RADIUS_CIRCLE, 0);
    lv_obj_set_style_border_width(ripple, 1, 0);
    lv_obj_set_style_border_color(ripple, lv_color_hex(DESKBOT_TOOL_FISH), 0);
    lv_obj_set_style_border_opa(ripple, LV_OPA_TRANSP, 0);

    body = face::Image(page, &kBody);
    lv_obj_set_pos(body, scene::kWoodfishBody.x, scene::kWoodfishBody.y);
    mallet = face::Image(page, &kMallet);
    lv_obj_set_pos(mallet, scene::kWoodfishMallet.x, scene::kWoodfishMallet.y);
    lv_image_set_pivot(mallet, DESKBOT_TOOL_WOODFISH_PIVOT_X, DESKBOT_TOOL_WOODFISH_PIVOT_Y);

    auto* target = lv_obj_create(page);
    lv_obj_remove_style_all(target);
    lv_obj_add_flag(target, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_remove_flag(target, LV_OBJ_FLAG_SCROLLABLE);
    face::Place(target, scene::kWoodfishStrike);
    DESKBOT_BIND_WOODFISH_STRIKE(target, page);

    count_label = face::Label(page, "0", DESKBOT_TOOL_TEXT, &lv_font_montserrat_40);
    face::Place(count_label, scene::kWoodfishCount);
    face::Place(face::Label(page, scene::kWoodfishCaption.text, DESKBOT_TOOL_MUTED), scene::kWoodfishCaption);
    LoadCount();
    UpdateCount();
    save_timer = lv_timer_create(SaveCount, DESKBOT_TOOL_WOODFISH_SAVE_MS, nullptr);
    if (save_timer) lv_timer_pause(save_timer);
    lv_obj_add_flag(page, LV_OBJ_FLAG_HIDDEN);
    return page;
}
