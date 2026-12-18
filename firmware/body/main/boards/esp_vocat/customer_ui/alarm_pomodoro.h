/*
 * SPDX-FileCopyrightText: 2024-2025 Espressif Systems (Shanghai) CO LTD
 * SPDX-License-Identifier: CC0-1.0
 */

#pragma once
#include "lvgl.h"

#define PAGE_POMODORO "POMODORO"

#ifdef __cplusplus
extern "C" {
#endif

lv_obj_t* alarm_pomodoro_create_with_parent(lv_obj_t* parent);
void alarm_pomodoro_visible(lv_obj_t* page, bool active);
void alarm_pomodoro_start_minutes(int32_t minutes);
void alarm_pomodoro_reset_to_zero(void);
bool alarm_pomodoro_get_status(int32_t* remaining_seconds, bool* running);
void alarm_pomodoro_start(void);
void alarm_pomodoro_pause(void);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
// Called from the LVGL input task with the display lock held.
bool alarm_pomodoro_start_diagnostic_minute(void);
#endif

#ifdef __cplusplus
}
#endif
