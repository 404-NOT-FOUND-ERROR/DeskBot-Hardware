#pragma once

#include "tool_face.h"

namespace deskbot_clock_face {

enum class Kind { Timer, Alarm };

struct Readout {
    lv_obj_t *left, *colon, *right;
    void Set(int first, int second) const;
};

struct Modes {
    lv_obj_t *left, *right;
    void Set(bool select_right, unsigned accent, bool enabled = true) const;
};

struct Adjustment {
    int x = 0, y = 0, initial = 0;
    bool active = false, vertical = false;
    void Begin(lv_point_t point, int value);
    int Steps(lv_point_t point);
    void Cancel() { active = false; }
};

lv_point_t Point(lv_event_t* event);
int Angle(lv_point_t point);
int Wrap(int value, int modulus);
int TimerMinutesAt(int angle);
lv_point_t Polar(int angle, int radius);

void Frame(lv_obj_t* page, Kind kind, const char* title, bool compact = false, bool ticks = true);
Readout Time(lv_obj_t* page);
lv_obj_t* Status(lv_obj_t* page);
lv_obj_t* Button(lv_obj_t* page, const deskbot_tool_scene::Object& spec);
lv_obj_t* Button(lv_obj_t* page, int center_offset, int y, int width, const char* text,
                 bool primary, lv_event_cb_t handler, void* user = nullptr);
lv_obj_t* RingTouch(lv_obj_t* page, const deskbot_tool_scene::Object& spec);
lv_obj_t* Progress(lv_obj_t* page, int stroke = DESKBOT_TOOL_CLOCK_ARC_WIDTH);
void SetProgress(lv_obj_t* progress, int from, int to);
void SetText(lv_obj_t* label, const char* text);

}  // namespace deskbot_clock_face
