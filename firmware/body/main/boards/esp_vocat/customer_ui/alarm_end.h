/*
 * SPDX-FileCopyrightText: 2024-2025 Espressif Systems (Shanghai) CO LTD
 * SPDX-License-Identifier: CC0-1.0
 */

#pragma once
#include "lvgl.h"

#define PAGE_TIME_UP "TIME_UP"

#ifdef __cplusplus
extern "C" {
#endif

lv_obj_t* alarm_time_up_create_with_parent(lv_obj_t* parent);
void alarm_time_up_visible(lv_obj_t* page, bool active);
void alarm_time_up_queue_timer(void);
void alarm_time_up_queue_clock(int index, int minute, bool snoozed);
void alarm_time_up_cancel_timer(void);
void alarm_time_up_cancel_clock(int index);
// Read under the display lock, alongside the alarm records.
bool alarm_time_up_clock_pending(int index);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
bool alarm_time_up_is_timer_current();
#endif

#ifdef __cplusplus
}
#endif
