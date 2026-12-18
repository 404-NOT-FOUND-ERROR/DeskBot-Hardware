#include "clock_face.h"
#include "src/core/lv_obj_event_private.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>

LV_FONT_DECLARE(deskbot_clock_digits);

namespace deskbot_clock_face {
namespace scene = deskbot_tool_scene;
namespace {
constexpr int kCenter = DESKBOT_DISPLAY_SCREEN_WIDTH / 2;
constexpr int kSize = DESKBOT_TOOL_CLOCK_TOUCH_SIZE;
constexpr int kRadius = DESKBOT_TOOL_CLOCK_RADIUS;

void Line(lv_layer_t* layer, lv_point_t a, lv_point_t b, lv_color_t color, int width = 1) {
    lv_area_t bounds{std::min(a.x, b.x) - width, std::min(a.y, b.y) - width,
                     std::max(a.x, b.x) + width, std::max(a.y, b.y) + width};
    const auto& clip = layer->_clip_area;
    if (bounds.x2 < clip.x1 || bounds.x1 > clip.x2 || bounds.y2 < clip.y1 || bounds.y1 > clip.y2) return;
    lv_draw_line_dsc_t line;
    lv_draw_line_dsc_init(&line);
    line.p1 = {a.x, a.y};
    line.p2 = {b.x, b.y};
    line.width = width;
    line.color = color;
    line.round_start = line.round_end = 1;
    lv_draw_line(layer, &line);
}

void Ticks(lv_event_t* event) {
    auto* layer = lv_event_get_layer(event);
    const auto color = lv_color_hex(DESKBOT_TOOL_CLOCK_TRACK);
    for (int angle = 0; angle < 360; angle += 6) {
        Line(layer, Polar(angle, kRadius - (angle % 30 ? 14 : 17)), Polar(angle, kRadius - 10),
             color, angle % 30 ? 1 : 2);
    }
}

void Icon(lv_event_t* event) {
    const bool alarm = lv_event_get_user_data(event) != nullptr;
    lv_area_t box;
    lv_obj_get_coords(lv_event_get_current_target_obj(event), &box);
    const auto color = lv_color_hex(alarm ? DESKBOT_TOOL_CLOCK_ALARM_ACCENT : DESKBOT_TOOL_CLOCK_TIMER_ACCENT);
    auto* layer = lv_event_get_layer(event);
    constexpr int size = DESKBOT_TOOL_CLOCK_TITLE_ICON;
    const auto p = [&](int x, int y) {
        return lv_point_t{box.x1 + x * size / 24, box.y1 + y * size / 24};
    };
    lv_draw_arc_dsc_t arc;
    lv_draw_arc_dsc_init(&arc);
    arc.color = color;
    arc.center = p(12, 13);
    arc.radius = size * 9 / 24;
    arc.width = 1;
    arc.end_angle = 360;
    lv_draw_arc(layer, &arc);
    Line(layer, p(12, 9), p(12, 13), color);
    Line(layer, p(12, 13), p(14, 15), color);
    if (alarm) {
        Line(layer, p(3, 6), p(7, 3), color);
        Line(layer, p(17, 3), p(21, 6), color);
        Line(layer, p(7, 19), p(5, 22), color);
        Line(layer, p(17, 19), p(19, 22), color);
    } else {
        Line(layer, p(9, 2), p(15, 2), color);
        Line(layer, p(12, 2), p(12, 5), color);
        Line(layer, p(18, 7), p(21, 4), color);
    }
}

lv_obj_t* Transparent(lv_obj_t* parent, int x, int y, int width, int height) {
    auto* obj = lv_obj_create(parent);
    lv_obj_remove_style_all(obj);
    lv_obj_remove_flag(obj, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_remove_flag(obj, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_size(obj, width, height);
    lv_obj_set_pos(obj, x, y);
    return obj;
}

lv_obj_t* DigitField(lv_obj_t* page, const scene::Object& spec, const char* value) {
    auto* field = Transparent(page, spec.x, spec.y, spec.w, spec.h);
    lv_obj_center(deskbot_tool_face::Label(field, value, DESKBOT_TOOL_TEXT, &deskbot_clock_digits));
    return field;
}

void Number(lv_obj_t* field, int value) {
    char text[3] = {char('0' + value / 10), char('0' + value % 10), 0};
    SetText(lv_obj_get_child(field, 0), text);
}
}  // namespace

void SetText(lv_obj_t* label, const char* text) {
    if (std::strcmp(lv_label_get_text(label), text)) lv_label_set_text(label, text);
}

void Readout::Set(int first, int second) const {
    Number(left, first);
    Number(right, second);
}

void Modes::Set(bool select_right, unsigned accent, bool enabled) const {
    for (auto* button : {left, right}) {
        const bool selected = (button == right) == select_right;
        auto* surface = lv_obj_get_child(button, 0);
        lv_obj_set_style_border_color(surface, lv_color_hex(selected ? accent : DESKBOT_TOOL_CLOCK_TRACK), 0);
        lv_obj_set_style_text_color(lv_obj_get_child(button, 1),
                                    lv_color_hex(selected ? accent : DESKBOT_TOOL_MUTED), 0);
        if (enabled) lv_obj_remove_state(button, LV_STATE_DISABLED);
        else lv_obj_add_state(button, LV_STATE_DISABLED);
    }
}

void Adjustment::Begin(lv_point_t point, int value) {
    x = point.x;
    y = point.y;
    initial = value;
    active = true;
    vertical = false;
}

int Adjustment::Steps(lv_point_t point) {
    const int dy = y - point.y;
    if (!vertical && std::abs(dy) >= 8 && std::abs(dy) * 5 > std::abs(x - point.x) * 6) vertical = true;
    return vertical ? dy / DESKBOT_TOOL_CLOCK_DRAG_STEP : 0;
}

lv_point_t Point(lv_event_t* event) {
    lv_point_t point{};
    if (auto* input = lv_event_get_indev(event)) lv_indev_get_point(input, &point);
    return point;
}

int Wrap(int value, int modulus) { return (value % modulus + modulus) % modulus; }

int Angle(lv_point_t point) {
    constexpr float degrees = 57.2957795f;
    return Wrap(int(std::lround(std::atan2(float(point.x - kCenter), float(kCenter - point.y)) * degrees)), 360);
}

int TimerMinutesAt(int angle) {
    const int distance = std::min(angle, 360 - angle);
    return std::clamp((distance * DESKBOT_TOOL_CLOCK_MAX_MINUTES + DESKBOT_TOOL_CLOCK_HALF_ANGLE / 2)
                      / DESKBOT_TOOL_CLOCK_HALF_ANGLE, 1, DESKBOT_TOOL_CLOCK_MAX_MINUTES);
}

lv_point_t Polar(int angle, int radius) {
    const int x = radius * lv_trigo_sin(Wrap(angle, 360));
    const int y = radius * lv_trigo_cos(Wrap(angle, 360));
    return {kCenter + x / LV_TRIGO_SIN_MAX, kCenter - y / LV_TRIGO_SIN_MAX};
}

void Frame(lv_obj_t* page, Kind kind, const char* title, bool compact, bool ticks) {
    const bool alarm = kind == Kind::Alarm;
    deskbot_tool_face::Background(page, alarm ? deskbot_tool_face::BackgroundKind::Alarm : deskbot_tool_face::BackgroundKind::Timer);
    if (ticks) {
        auto* dial = Transparent(page, 0, 0, kCenter * 2, kCenter * 2);
        lv_obj_add_event_cb(dial, Ticks, LV_EVENT_DRAW_MAIN, nullptr);
        auto* track = Progress(page, alarm ? 2 : DESKBOT_TOOL_CLOCK_ARC_WIDTH);
        lv_obj_set_style_arc_color(track, lv_color_hex(DESKBOT_TOOL_CLOCK_TRACK), LV_PART_INDICATOR);
        if (alarm) SetProgress(track, 0, 360);
        else SetProgress(track, -DESKBOT_TOOL_CLOCK_HALF_ANGLE, DESKBOT_TOOL_CLOCK_HALF_ANGLE);
    }
    const int size = DESKBOT_TOOL_CLOCK_TITLE_ICON;
    const int gap = DESKBOT_TOOL_CLOCK_TITLE_GAP;
    auto* label = deskbot_tool_face::Label(page, title, DESKBOT_TOOL_TEXT);
    lv_obj_update_layout(label);
    auto* icon = Transparent(page, kCenter - size / 2, DESKBOT_TOOL_CLOCK_TITLE_Y, size, size);
    if (compact) {
        const int caption_width = lv_obj_get_width(label);
        const int left = kCenter - (size + gap + caption_width) / 2;
        lv_obj_set_pos(icon, left, DESKBOT_TOOL_CLOCK_COMPACT_TITLE_Y);
        lv_obj_set_pos(label, left + size + gap, DESKBOT_TOOL_CLOCK_COMPACT_TITLE_Y + 1);
    } else {
        lv_obj_align(label, LV_ALIGN_TOP_MID, 0, DESKBOT_TOOL_CLOCK_TITLE_Y + size + gap);
    }
    lv_obj_add_event_cb(icon, Icon, LV_EVENT_DRAW_MAIN, alarm ? icon : nullptr);
}

Readout Time(lv_obj_t* page) {
    return {DigitField(page, scene::kClockLeft, "00"),
            DigitField(page, scene::kClockColon, scene::kClockColon.text),
            DigitField(page, scene::kClockRight, "00")};
}

lv_obj_t* Status(lv_obj_t* page) {
    auto* label = deskbot_tool_face::Label(page, "", DESKBOT_TOOL_MUTED);
    deskbot_tool_face::Place(label, scene::kClockStatus);
    return label;
}

lv_obj_t* Button(lv_obj_t* page, int center_offset, int y, int width, const char* text,
                 bool primary, lv_event_cb_t handler, void* user) {
    auto* button = lv_button_create(page);
    lv_obj_remove_style_all(button);
    lv_obj_remove_flag(button, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_set_size(button, width, kSize);
    lv_obj_set_pos(button, DESKBOT_DISPLAY_SCREEN_WIDTH / 2 - width / 2 + center_offset, y);
    auto* surface = Transparent(button, 0, 0, width, DESKBOT_TOOL_CLOCK_SURFACE_HEIGHT);
    deskbot_tool_face::Pill(surface, primary ? DESKBOT_TOOL_TEXT : DESKBOT_TOOL_CLOCK_INK);
    lv_obj_set_size(surface, width, DESKBOT_TOOL_CLOCK_SURFACE_HEIGHT);
    lv_obj_center(surface);
    lv_obj_set_style_border_width(surface, primary ? 0 : 1, 0);
    lv_obj_set_style_border_color(surface, lv_color_hex(DESKBOT_TOOL_CLOCK_TRACK), 0);
    lv_obj_center(deskbot_tool_face::Label(button, text, primary ? DESKBOT_TOOL_CLOCK_INK : DESKBOT_TOOL_TEXT));
    if (handler) lv_obj_add_event_cb(button, handler, LV_EVENT_SHORT_CLICKED, user);
    lv_obj_add_event_cb(button, [](lv_event_t* event) {
        auto* obj = lv_event_get_current_target_obj(event);
        const auto code = lv_event_get_code(event);
        if (code == LV_EVENT_PRESSED || code == LV_EVENT_RELEASED || code == LV_EVENT_PRESS_LOST) {
            lv_obj_set_style_opa(lv_obj_get_child(obj, 0), code == LV_EVENT_PRESSED ? LV_OPA_70 : LV_OPA_COVER, 0);
        }
    }, LV_EVENT_ALL, nullptr);
    return button;
}

lv_obj_t* Button(lv_obj_t* page, const scene::Object& spec) {
    auto* button = Button(page, 0, spec.y, spec.w, spec.text, spec.primary, nullptr);
    deskbot_tool_face::Place(button, spec);
    return button;
}

lv_obj_t* RingTouch(lv_obj_t* page, const scene::Object& spec) {
    auto* ring = Transparent(page, spec.x, spec.y, spec.w, spec.h);
    lv_obj_add_flag(ring, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_add_flag(ring, LV_OBJ_FLAG_ADV_HITTEST);
    lv_obj_add_flag(ring, LV_OBJ_FLAG_PRESS_LOCK);
    lv_obj_add_event_cb(ring, [](lv_event_t* event) {
        auto* hit = lv_event_get_hit_test_info(event);
        const int x = hit->point->x - kCenter;
        const int y = hit->point->y - kCenter;
        const int distance = x * x + y * y;
        constexpr int inner = DESKBOT_TOOL_CLOCK_RING_INNER;
        constexpr int outer = DESKBOT_TOOL_CLOCK_RING_OUTER;
        // The existing edge gestures stay reachable around the circular scale.
        constexpr int edge = kCenter - DESKBOT_DISPLAY_SWIPE_EDGE_DEPTH;
        constexpr int band = DESKBOT_DISPLAY_SWIPE_CENTER_HALF_RANGE;
        const bool navigation = (std::abs(x) >= edge && std::abs(y) <= band) ||
                                (std::abs(y) >= edge && std::abs(x) <= band);
        hit->res = !navigation && distance >= inner * inner && distance <= outer * outer;
    }, LV_EVENT_HIT_TEST, nullptr);
    return ring;
}

lv_obj_t* Progress(lv_obj_t* page, int stroke) {
    auto* arc = lv_arc_create(page);
    lv_obj_remove_style_all(arc);
    lv_obj_remove_flag(arc, LV_OBJ_FLAG_CLICKABLE);
    lv_obj_set_size(arc, kRadius * 2 + stroke, kRadius * 2 + stroke);
    lv_obj_center(arc);
    lv_obj_set_style_arc_width(arc, stroke, LV_PART_INDICATOR);
    lv_obj_set_style_arc_rounded(arc, true, LV_PART_INDICATOR);
    lv_obj_set_style_arc_color(arc, lv_color_hex(DESKBOT_TOOL_CLOCK_TIMER_ACCENT), LV_PART_INDICATOR);
    // Anchor LVGL's angle origin at the left edge of the timer sweep.
    lv_arc_set_rotation(arc, 270 - DESKBOT_TOOL_CLOCK_HALF_ANGLE);
    return arc;
}

void SetProgress(lv_obj_t* arc, int from, int to) {
    if (to - from == 360) {
        lv_arc_set_angles(arc, 0, 360);
        return;
    }
    lv_arc_set_angles(arc, from + DESKBOT_TOOL_CLOCK_HALF_ANGLE, to + DESKBOT_TOOL_CLOCK_HALF_ANGLE);
}

}  // namespace deskbot_clock_face
