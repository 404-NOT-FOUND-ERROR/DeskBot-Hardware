/*
 * SPDX-FileCopyrightText: 2024-2025 Espressif Systems (Shanghai) CO LTD
 * SPDX-License-Identifier: CC0-1.0
 */

#pragma once
#include "lvgl.h"

#define PAGE_SLEEP "SLEEP"
#define DESKBOT_CLOCK_ALARM_COUNT 2

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    int32_t hour, minute;
    bool enabled, once, snoozed;
    int64_t next_at;
    bool next_is_snooze;
} deskbot_clock_alarm_info_t;

typedef enum {
    CLOCK_ALARM_KEEP = -1,
    CLOCK_ALARM_DAILY,
    CLOCK_ALARM_ONCE,
} deskbot_clock_repeat_t;

typedef enum {
    CLOCK_ALARM_OK,
    CLOCK_ALARM_INVALID,
    CLOCK_ALARM_UNAVAILABLE,
    CLOCK_ALARM_FULL,
    CLOCK_ALARM_INACTIVE,
    CLOCK_ALARM_SAVE_FAILED,
} deskbot_clock_alarm_result_t;

lv_obj_t* alarm_sleep_24h_create_with_parent(lv_obj_t* parent);
void alarm_sleep_24h_visible(lv_obj_t* page, bool active);
bool alarm_sleep_24h_set_end_time(int32_t hour, int32_t minute);
bool alarm_sleep_24h_list(deskbot_clock_alarm_info_t* records);
deskbot_clock_alarm_result_t alarm_sleep_24h_add(int32_t hour, int32_t minute, bool once,
                                               int* index, deskbot_clock_alarm_info_t* info);
// Pass -1 for either time field to keep its existing value.
deskbot_clock_alarm_result_t alarm_sleep_24h_update(int index, int32_t hour, int32_t minute,
                                                  deskbot_clock_repeat_t repeat,
                                                  deskbot_clock_alarm_info_t* info);
bool alarm_sleep_24h_cancel(int index);
bool alarm_sleep_24h_snooze(int index);

#ifdef __cplusplus
}
#endif
