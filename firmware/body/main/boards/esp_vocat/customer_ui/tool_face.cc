#define DESKBOT_INCLUDE_BACKGROUND_ART
#include "tool_face.h"

#if DESKBOT_N32R16_PROFILE
#include <array>
#include <esp_heap_caps.h>
#include <esp_log.h>
#include <esp_timer.h>
#include "src/draw/lv_draw_buf_private.h"
#endif

namespace deskbot_tool_face {
namespace {
void Pill(lv_obj_t* object, unsigned fill, lv_opa_t pressed_opacity) {
    // Tool pages create widgets under the LVGL lock.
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
    lv_obj_remove_style_all(object);
    lv_obj_add_style(object, &shape, LV_PART_MAIN);
    if (pressed_opacity == DESKBOT_TOOL_PILL_PRESSED_OPACITY) {
        lv_obj_add_style(object, &pressed, LV_STATE_PRESSED);
    } else {
        lv_obj_set_style_opa(object, pressed_opacity, LV_STATE_PRESSED);
    }
    lv_obj_set_style_bg_color(object, lv_color_hex(fill), 0);
    lv_obj_remove_flag(object, LV_OBJ_FLAG_SCROLLABLE);
}

constexpr lv_image_dsc_t sources[] = {
    Art(kWoodfishBackgroundPixels, kWoodfishBackgroundWidth, kWoodfishBackgroundHeight, LV_COLOR_FORMAT_RGB565),
    Art(kMemoBackground, DESKBOT_MEMO_ART_SIZE, DESKBOT_MEMO_ART_SIZE, LV_COLOR_FORMAT_RGB565),
    Art(kClockTimerBackground, DESKBOT_CLOCK_ART_SIZE, DESKBOT_CLOCK_ART_SIZE, LV_COLOR_FORMAT_RGB565),
    Art(kClockAlarmBackground, DESKBOT_CLOCK_ART_SIZE, DESKBOT_CLOCK_ART_SIZE, LV_COLOR_FORMAT_RGB565),
    Art(kShellBackgroundPixels, kShellBackgroundWidth, kShellBackgroundHeight, LV_COLOR_FORMAT_RGB565),
};
static_assert(sizeof(sources) / sizeof(sources[0]) == static_cast<unsigned>(BackgroundKind::Count));
#if DESKBOT_N32R16_PROFILE
// Full-size pixels stay resident for the LVGL lifetime. Pages borrow these five slots.
std::array<lv_draw_buf_t*, static_cast<unsigned>(BackgroundKind::Count)> backgrounds{};
size_t cached_bytes = 0;

lv_draw_buf_t* ScaleBackground(lv_obj_t* page, const lv_image_dsc_t* art) {
    // Keep optional full-size pixels out of internal SRAM, including fallback.
    static const lv_draw_buf_handlers_t handlers = [] {
        auto value = *lv_draw_buf_get_handlers();
        value.buf_malloc_cb = [](size_t size, lv_color_format_t) -> void* {
            return heap_caps_malloc(size + LV_DRAW_BUF_ALIGN - 1, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
        };
        value.buf_free_cb = [](void* pixels) { heap_caps_free(pixels); };
        return value;
    }();
    auto* pixels = lv_draw_buf_create_ex(&handlers, DESKBOT_DISPLAY_SCREEN_WIDTH,
                                         DESKBOT_DISPLAY_SCREEN_HEIGHT, LV_COLOR_FORMAT_RGB565,
                                         LV_STRIDE_AUTO);
    if (!pixels) return nullptr;

    auto* canvas = lv_canvas_create(page);
    lv_obj_add_flag(canvas, LV_OBJ_FLAG_HIDDEN);
    lv_canvas_set_draw_buf(canvas, pixels);
    lv_canvas_fill_bg(canvas, lv_color_hex(DESKBOT_TOOL_SURFACE), LV_OPA_COVER);
    lv_layer_t layer;
    lv_canvas_init_layer(canvas, &layer);
    lv_draw_image_dsc_t draw;
    lv_draw_image_dsc_init(&draw);
    draw.src = art;
    const int width = art->header.w;
    const int height = art->header.h;
    draw.pivot = {width / 2, height / 2};
    draw.scale_x = draw.scale_y = DESKBOT_DISPLAY_SCREEN_WIDTH * LV_SCALE_NONE / width;
    draw.antialias = true;
    const int x = (DESKBOT_DISPLAY_SCREEN_WIDTH - width) / 2;
    const int y = (DESKBOT_DISPLAY_SCREEN_HEIGHT - height) / 2;
    draw.image_area = {x, y, x + width - 1, y + height - 1};
    lv_draw_image(&layer, &draw, &draw.image_area);
    lv_canvas_finish_layer(canvas, &layer);
    // Canvas borrows the draw buffer. The bounded registry owns it for the LVGL lifetime.
    lv_obj_delete(canvas);
    return pixels;
}
lv_draw_buf_t* CachedBackground(lv_obj_t* page, BackgroundKind kind) {
    auto& pixels = backgrounds[static_cast<unsigned>(kind)];
    if (pixels) return pixels;
    constexpr size_t bytes = DESKBOT_DISPLAY_SCREEN_WIDTH * DESKBOT_DISPLAY_SCREEN_HEIGHT * 2;
    if (cached_bytes + bytes > DESKBOT_BACKGROUND_CACHE_BYTES) return nullptr;
    pixels = ScaleBackground(page, &sources[static_cast<unsigned>(kind)]);
    if (pixels) cached_bytes += pixels->data_size;
    return pixels;
}
#endif
}  // namespace

lv_obj_t* Button(lv_obj_t* parent, const deskbot_tool_scene::Object& spec,
                 unsigned fill, unsigned ink, int surface_height) {
    auto* button = lv_button_create(parent);
    auto* surface = button;
    if (surface_height > 0) {
        lv_obj_remove_style_all(button);
        lv_obj_remove_flag(button, LV_OBJ_FLAG_SCROLLABLE);
        // Clock controls keep the surface first and the label second for page updates.
        surface = lv_obj_create(button);
    }
    Pill(surface, fill, spec.pressed_opacity);
    Place(button, spec);
    if (surface_height > 0) {
        lv_obj_remove_flag(surface, LV_OBJ_FLAG_CLICKABLE);
        lv_obj_set_size(surface, spec.w, surface_height);
        lv_obj_center(surface);
        lv_obj_add_event_cb(button, [](lv_event_t* event) {
            auto* surface = static_cast<lv_obj_t*>(lv_event_get_user_data(event));
            const auto code = lv_event_get_code(event);
            if (code == LV_EVENT_PRESSED) lv_obj_add_state(surface, LV_STATE_PRESSED);
            else if (code == LV_EVENT_RELEASED || code == LV_EVENT_PRESS_LOST) {
                lv_obj_remove_state(surface, LV_STATE_PRESSED);
            }
        }, LV_EVENT_ALL, surface);
    }
    lv_obj_center(Label(button, spec.text, ink));
    return button;
}

void PreloadBackgrounds(lv_obj_t* parent) {
#if DESKBOT_N32R16_PROFILE && DESKBOT_BACKGROUND_PRELOAD
    const auto started = esp_timer_get_time();
    unsigned count = 0;
    for (unsigned i = 0; i < static_cast<unsigned>(BackgroundKind::Count); ++i) {
        if (CachedBackground(parent, static_cast<BackgroundKind>(i))) ++count;
    }
    ESP_LOGI("ToolFace", "startup backgrounds: %u/5, %u PSRAM bytes, %u us", count,
             unsigned(cached_bytes), unsigned(esp_timer_get_time() - started));
#endif
}

void Background(lv_obj_t* page, BackgroundKind kind) {
    const auto* art = &sources[static_cast<unsigned>(kind)];
    auto* image = Image(page, art);
#if DESKBOT_N32R16_PROFILE
    if (auto* pixels = CachedBackground(page, kind)) {
        lv_image_set_src(image, pixels);
        lv_obj_center(image);
        return;
    }
#endif
    lv_obj_center(image);
    lv_image_set_scale(image, DESKBOT_DISPLAY_SCREEN_WIDTH * LV_SCALE_NONE / art->header.w);
}

}  // namespace deskbot_tool_face
