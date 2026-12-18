#ifndef LVGL_DISPLAY_BRIDGE_H
#define LVGL_DISPLAY_BRIDGE_H

#include "lvgl.h"
#include "config.h"
#include "deskbot_display_menu_layout.h"

/**
 * @file ui_bridge.h
 * @brief Bridge between LVGL and xiaozhi display module
 *
 * This module provides a unified interface for managing LVGL pages and gestures,
 * making it easy for users to add their own third-party UIs.
 */

/* Page name constants */
#define UI_BRIDGE_PAGE_HOME                      "DUMMY"  /* Base emote display page */

/* Gesture detection constants */
#define UI_BRIDGE_GESTURE_LONG_PRESS_TIME_MS     500      /* Long press duration in milliseconds */
#define UI_BRIDGE_GESTURE_SWIPE_THRESHOLD        DESKBOT_DISPLAY_SWIPE_MIN_DISTANCE

/* Gesture start position validation constants */
#define UI_BRIDGE_EDGE_THRESHOLD                 DESKBOT_DISPLAY_SWIPE_EDGE_DEPTH
#define UI_BRIDGE_CENTER_RANGE                   DESKBOT_DISPLAY_SWIPE_CENTER_HALF_RANGE
#define UI_BRIDGE_CENTER_X                       (DESKBOT_DISPLAY_SCREEN_WIDTH / 2)
#define UI_BRIDGE_CENTER_Y                       (DESKBOT_DISPLAY_SCREEN_HEIGHT / 2)

#ifdef __cplusplus
static_assert(DISPLAY_WIDTH == DESKBOT_DISPLAY_SCREEN_WIDTH &&
              DISPLAY_HEIGHT == DESKBOT_DISPLAY_SCREEN_HEIGHT,
              "The menu layout must match the board display");
class Display;
extern "C" {
#endif

/**
 * @brief Gesture event types
 */
typedef enum {
    UI_BRIDGE_GESTURE_NONE = 0,
    UI_BRIDGE_GESTURE_SWIPE_LEFT,
    UI_BRIDGE_GESTURE_SWIPE_RIGHT,
    UI_BRIDGE_GESTURE_SWIPE_UP,
    UI_BRIDGE_GESTURE_SWIPE_DOWN,
    UI_BRIDGE_GESTURE_SHORT_PRESS,
    UI_BRIDGE_GESTURE_LONG_PRESS,
} ui_bridge_gesture_type_t;

/**
 * @brief Page switch callback function type
 *
 * When a gesture navigation occurs, this callback is called with the target page ID.
 * If callback returns true, the default page switching is skipped.
 *
 * @param target_page Target page ID to switch to
 * @param user_data User data passed when registering the callback
 * @return true if handled (skip default switch), false to use default switch
 */
typedef bool (*ui_bridge_page_switch_cb_t)(const char *target_page, void *user_data);

/**
 * @brief Initialize LVGL display bridge
 *
 * This function initializes the bridge between LVGL and xiaozhi display module.
 * It creates the base emote container and sets up page management.
 *
 * @param display Pointer to the Display instance created by the board
 */
#ifdef __cplusplus
void ui_bridge_init(Display *display);
#else
void ui_bridge_init(void *display);
#endif

/**
 * @brief Attach gesture event handler to input device
 *
 * Attaches gesture detection and page navigation handler to the LVGL input device.
 *
 * @param indev Pointer to the LVGL input device
 */
void ui_bridge_attach_gesture_handler(lv_indev_t *indev);

/**
 * @brief Register a page container for page switching
 *
 * Registers a page container that can be switched to via gesture navigation.
 * By default, the page will be included in cycle navigation.
 *
 * @param page_id Unique page identifier (e.g., "DUMMY", "POMODORO", "SLEEP", "PAGE_TIME_UP")
 * @param container Pointer to pointer of the container object
 * @return true if registration successful, false otherwise
 */
bool ui_bridge_register_page(const char *page_id, lv_obj_t **container);

/**
 * @brief Register a page container for page switching with cycle control
 *
 * Registers a page container that can be switched to via gesture navigation.
 *
 * @param page_id Unique page identifier (e.g., "DUMMY", "POMODORO", "SLEEP", "PAGE_TIME_UP")
 * @param container Pointer to pointer of the container object
 * @param in_cycle Whether this page should be included in cycle navigation (true) or skipped (false)
 * @return true if registration successful, false otherwise
 */
bool ui_bridge_register_page_with_cycle(const char *page_id, lv_obj_t **container, bool in_cycle);

/* Visibility callbacks run under the LVGL lock and should defer I/O. */
typedef void (*ui_bridge_page_visibility_cb_t)(lv_obj_t* container, bool visible);
bool ui_bridge_register_page_with_visibility(const char *page_id, lv_obj_t **container, bool in_cycle,
                                             ui_bridge_page_visibility_cb_t visibility);

/**
 * @brief Switch to specified page
 *
 * This function handles all page visibility and state management in one call.
 *
 * @param page_id Target page ID to switch to
 */
void ui_bridge_switch_page(const char *page_id);

/**
 * @brief Get current page ID
 *
 * @return Current page ID, or NULL if no page is active
 */
const char *ui_bridge_get_current_page(void);
void ui_bridge_claim_touch_gesture(void);

/**
 * @brief Set page switch callback for custom handling
 *
 * When a gesture navigation occurs, this callback is called with the target page ID.
 * If callback returns true, the default page switching is skipped.
 *
 * @param cb Callback function (NULL to disable)
 * @param user_data User data to pass to callback
 */
void ui_bridge_set_page_switch_callback(ui_bridge_page_switch_cb_t cb, void *user_data);

#ifdef __cplusplus
}
#endif

#endif // LVGL_DISPLAY_BRIDGE_H
