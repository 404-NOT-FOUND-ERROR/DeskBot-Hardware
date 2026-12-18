#include "ui_bridge.h"
#include "board.h"
#include "wifi_board.h"
#include "display/emote_display.h"
#include "customer_ui/alarm_api.h"
#include "application.h"
#include "system_info.h"
#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE
#include "studio_role_player.h"
#endif
#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && DESKBOT_FACE_RASTER
#include "studio_live_gaze.h"
#endif
#if CONFIG_DESKBOT_STUDIO_RUNTIME_SNAPSHOT_ENABLE
#include "studio_runtime_state.h"
#endif
#include <wifi_station.h>
#include <esp_log.h>
#include <lvgl.h>
#include <esp_lv_adapter.h>
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
#include "studio_display_lab.h"
#include "studio_device_link.h"
#include "customer_ui/alarm_muyu.h"
#include "customer_ui/alarm_sleep_24h.h"
#include "customer_ui/alarm_pomodoro.h"
#include "customer_ui/alarm_end.h"
#if DESKBOT_N32R16_PROFILE
#include "customer_ui/shell_page.h"
#include <esp_attr.h>
#endif
#include <algorithm>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#endif

#define TAG "ui_bridge"

/* Gesture detection state structure */
typedef struct {
    bool active;
    bool handled;
    lv_coord_t start_x;
    lv_coord_t start_y;
    uint32_t press_start_time;
} ui_bridge_gesture_state_t;

/* Gesture detection state */
static ui_bridge_gesture_state_t s_gesture_state = {
    .active = false,
    .handled = false,
    .start_x = 0,
    .start_y = 0,
    .press_start_time = 0,
};

/* Page management using linked list */
typedef struct ui_bridge_page_node {
    const char *page_id;
    lv_obj_t **container;
    bool in_cycle;  /* Whether this page should be included in cycle navigation */
    ui_bridge_page_visibility_cb_t visibility;
    struct ui_bridge_page_node *next;
} ui_bridge_page_node_t;

static ui_bridge_page_node_t *s_page_list = NULL;  /* Linked list head */
static const char *s_current_page = NULL;
static ui_bridge_page_switch_cb_t s_page_switch_cb = NULL;
static void *s_page_switch_user_data = NULL;

/* Base emote UI container */
static lv_obj_t *s_base_container = NULL;
/* Center icon container for event monitoring */
static lv_obj_t *s_center_icon = NULL;

/* Cached display pointer for emote refresh */
static emote::EmoteDisplay *s_cached_emote_display = nullptr;

/* Forward declarations */
static void ui_bridge_handle_gesture_navigation(ui_bridge_gesture_type_t gesture_type);
static void ui_bridge_refresh_emote_display(void);
static bool ui_bridge_check_gesture_start_position(ui_bridge_gesture_type_t gesture, lv_coord_t start_x, lv_coord_t start_y);

/**
 * @brief Check if gesture start position is valid for the given gesture direction
 *
 * Valid start positions:
 * - SWIPE_UP:   Bottom edge (y > DISPLAY_HEIGHT - EDGE_THRESHOLD) and center X (±CENTER_RANGE)
 * - SWIPE_DOWN: Top edge (y < EDGE_THRESHOLD) and center X (±CENTER_RANGE)
 * - SWIPE_LEFT: Right edge (x > DISPLAY_WIDTH - EDGE_THRESHOLD) and center Y (±CENTER_RANGE)
 * - SWIPE_RIGHT: Left edge (x < EDGE_THRESHOLD) and center Y (±CENTER_RANGE)
 */
static bool ui_bridge_check_gesture_start_position(ui_bridge_gesture_type_t gesture, lv_coord_t start_x, lv_coord_t start_y)
{
    bool result = false;
    switch (gesture) {
    case UI_BRIDGE_GESTURE_SWIPE_UP:
        /* Must start from bottom edge and center X */
        result = (start_y > (DISPLAY_HEIGHT - UI_BRIDGE_EDGE_THRESHOLD)) &&
               (LV_ABS(start_x - UI_BRIDGE_CENTER_X) <= UI_BRIDGE_CENTER_RANGE);
        break;

    case UI_BRIDGE_GESTURE_SWIPE_DOWN:
        /* Must start from top edge and center X */
        result = (start_y < UI_BRIDGE_EDGE_THRESHOLD) &&
               (LV_ABS(start_x - UI_BRIDGE_CENTER_X) <= UI_BRIDGE_CENTER_RANGE);
        break;

    case UI_BRIDGE_GESTURE_SWIPE_LEFT:
        /* Must start from right edge and center Y */
        result = (start_x > (DISPLAY_WIDTH - UI_BRIDGE_EDGE_THRESHOLD)) &&
               (LV_ABS(start_y - UI_BRIDGE_CENTER_Y) <= UI_BRIDGE_CENTER_RANGE);
        break;

    case UI_BRIDGE_GESTURE_SWIPE_RIGHT:
        /* Must start from left edge and center Y */
        result = (start_x < UI_BRIDGE_EDGE_THRESHOLD) &&
               (LV_ABS(start_y - UI_BRIDGE_CENTER_Y) <= UI_BRIDGE_CENTER_RANGE);
        break;

    default:
        result = true;  /* No position requirement for other gestures */
        break;
    }
    return result;
}

#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && DESKBOT_FACE_RASTER
static lv_indev_read_cb_t s_touch_read = nullptr;
static deskbot_face::GazeContact s_gaze_contact;

static void ui_bridge_read_gaze(lv_indev_t *indev, lv_indev_data_t *data)
{
    // The DeskBot adapter reports screen coordinates with LVGL rotation at zero.
    s_touch_read(indev, data);
    const int x = data->point.x;
    const int y = data->point.y;
    const bool home = s_current_page && strcmp(s_current_page, UI_BRIDGE_PAGE_HOME) == 0;
    const bool edge = ui_bridge_check_gesture_start_position(UI_BRIDGE_GESTURE_SWIPE_LEFT, x, y)
                   || ui_bridge_check_gesture_start_position(UI_BRIDGE_GESTURE_SWIPE_RIGHT, x, y)
                   || ui_bridge_check_gesture_start_position(UI_BRIDGE_GESTURE_SWIPE_UP, x, y)
                   || ui_bridge_check_gesture_start_position(UI_BRIDGE_GESTURE_SWIPE_DOWN, x, y);
    if (s_gaze_contact.Update(x, y, data->state == LV_INDEV_STATE_PRESSED,
                              home, edge, UI_BRIDGE_GESTURE_SWIPE_THRESHOLD)) {
        deskbot_role::SetGazePoint(x, y);
    } else {
        deskbot_role::ReleaseGaze();
    }
}
#endif

/* Touch gesture event callback */
static void ui_bridge_gesture_event_cb(lv_event_t *e)
{
    lv_event_code_t code = lv_event_get_code(e);
    lv_indev_t *indev = lv_indev_get_act();
    ui_bridge_gesture_state_t *state = &s_gesture_state;

    switch (code) {
    case LV_EVENT_PRESSED:
        if (indev) {
            lv_point_t p;
            lv_indev_get_point(indev, &p);
            state->active = true;
            state->handled = false;
            state->start_x = p.x;
            state->start_y = p.y;
            state->press_start_time = lv_tick_get();
            ESP_LOGD(TAG, "press at (%ld, %ld)", (long)p.x, (long)p.y);
        } else {
            ESP_LOGW(TAG, "press but indev is NULL");
        }
        break;

    case LV_EVENT_RELEASED:
    case LV_EVENT_PRESS_LOST: {
        if (!state->active || !indev) {
            state->active = false;
            state->handled = false;
            break;
        }

        lv_point_t p;
        lv_indev_get_point(indev, &p);
        lv_coord_t dx = p.x - state->start_x;
        lv_coord_t dy = p.y - state->start_y;
        uint32_t press_duration = lv_tick_elaps(state->press_start_time);

        ESP_LOGD(TAG, "release: dx=%ld, dy=%ld, duration=%lu ms, handled=%d",
                 (long)dx, (long)dy, press_duration, state->handled);

        /* Check for swipe gesture on release (if not already handled) */
        if (!state->handled) {
            /* Only recognize as swipe if one axis exceeds threshold while the other doesn't */
            /* If both exceed threshold, it's likely dragging (e.g., arc), not a swipe */
            bool dx_exceeds = LV_ABS(dx) >= UI_BRIDGE_GESTURE_SWIPE_THRESHOLD;
            bool dy_exceeds = LV_ABS(dy) >= UI_BRIDGE_GESTURE_SWIPE_THRESHOLD;

            if ((dx_exceeds && !dy_exceeds) || (!dx_exceeds && dy_exceeds)) {
                ui_bridge_gesture_type_t gesture = UI_BRIDGE_GESTURE_NONE;

                /* Determine swipe direction based on dominant axis */
                if (LV_ABS(dx) > LV_ABS(dy)) {
                    /* Horizontal swipe */
                    if (dx < 0) {
                        gesture = UI_BRIDGE_GESTURE_SWIPE_LEFT;
                    } else {
                        gesture = UI_BRIDGE_GESTURE_SWIPE_RIGHT;
                    }
                } else {
                    /* Vertical swipe */
                    if (dy < 0) {
                        gesture = UI_BRIDGE_GESTURE_SWIPE_UP;
                    } else {
                        gesture = UI_BRIDGE_GESTURE_SWIPE_DOWN;
                    }
                }

                if (gesture != UI_BRIDGE_GESTURE_NONE) {
                    if (ui_bridge_check_gesture_start_position(gesture, state->start_x, state->start_y)) {
                        ESP_LOGD(TAG, "swipe detected: %d (start: %ld, %ld)", gesture,
                                 (long)state->start_x, (long)state->start_y);
                        ui_bridge_handle_gesture_navigation(gesture);
                        state->handled = true;
                    } else {
                        ESP_LOGE(TAG, "swipe gesture %d rejected: invalid start position (%ld, %ld)",
                                 gesture, (long)state->start_x, (long)state->start_y);
                    }
                }
            } else if (dx_exceeds && dy_exceeds) {
                ESP_LOGW(TAG, "Both axes exceed threshold (dx=%ld, dy=%ld) - treating as drag, not swipe",
                         (long)dx, (long)dy);
            } else {
                /* It's a press (not a swipe) */
                ui_bridge_gesture_type_t gesture;
                if (press_duration >= UI_BRIDGE_GESTURE_LONG_PRESS_TIME_MS) {
                    gesture = UI_BRIDGE_GESTURE_LONG_PRESS;
                } else {
                    gesture = UI_BRIDGE_GESTURE_SHORT_PRESS;
                }
                ESP_LOGD(TAG, "press detected: %d (duration: %lu ms, dx: %ld, dy: %ld)", gesture, press_duration, LV_ABS(dx), LV_ABS(dy));
            }
        }

        state->active = false;
        state->handled = false;
        break;
    }

    default:
        /* Ignore all other events (LV_EVENT_FLUSH_WAIT_START, LV_EVENT_VSYNC, etc.) */
        break;
    }
}

/* Internal function to refresh emote display */
static void ui_bridge_refresh_emote_display(void)
{
    if (s_cached_emote_display == nullptr) {
        Display *base_display = Board::GetInstance().GetDisplay();
        if (!base_display) {
            ESP_LOGI(TAG, "Refresh all: base_display is nullptr");
            return;
        }
        s_cached_emote_display = dynamic_cast<emote::EmoteDisplay *>(base_display);
        if (!s_cached_emote_display) {
            ESP_LOGI(TAG, "Refresh all: emote_display is nullptr");
            return;
        }
    }

    if (s_cached_emote_display) {
        s_cached_emote_display->RefreshAll();
    }
}

/* Internal function to handle gesture-based page navigation */
static void ui_bridge_handle_gesture_navigation(ui_bridge_gesture_type_t gesture_type)
{
    /* Map gesture to page direction */
    int direction = 0;
    const char *gesture_name = NULL;

    switch (gesture_type) {
    case UI_BRIDGE_GESTURE_SWIPE_LEFT:
    case UI_BRIDGE_GESTURE_SWIPE_DOWN:
        direction = -1;  /* Previous page */
        gesture_name = (gesture_type == UI_BRIDGE_GESTURE_SWIPE_LEFT) ? "LEFT" : "DOWN";
        break;
    case UI_BRIDGE_GESTURE_SWIPE_RIGHT:
    case UI_BRIDGE_GESTURE_SWIPE_UP:
        direction = 1;   /* Next page */
        gesture_name = (gesture_type == UI_BRIDGE_GESTURE_SWIPE_RIGHT) ? "RIGHT" : "UP";
        break;
    default:
        return;
    }

    /* Check if page containers are registered */
    if (s_page_list == NULL) {
        ESP_LOGW(TAG, "No page containers registered");
        return;
    }

    /* Count total pages (only those in cycle) and find current page index */
    unsigned int total_count = 0;
    int current_index = -1;
    ui_bridge_page_node_t *node = s_page_list;
    while (node != NULL) {
        if (node->in_cycle) {
            if (node->page_id == s_current_page) {
                current_index = (int)total_count;
            }
            total_count++;
        }
        node = node->next;
    }

    /* If current page is not in registered list or no cycle pages, ignore gesture */
    if (current_index < 0 || total_count == 0) {
        return;
    }

    /* Calculate next page index with round-robin */
    int next_index = (current_index + direction + (int)total_count) % (int)total_count;

    /* Find target page by index (only counting cycle pages) */
    const char *target_page = NULL;
    const char *current_name = "UNKNOWN";
    const char *next_name = "UNKNOWN";
    node = s_page_list;
    int index = 0;
    while (node != NULL) {
        if (node->in_cycle) {
            if (index == current_index) {
                current_name = node->page_id ? node->page_id : "UNKNOWN";
            }
            if (index == next_index) {
                target_page = node->page_id;
                next_name = node->page_id ? node->page_id : "UNKNOWN";
            }
            index++;
        }
        node = node->next;
    }

    ESP_LOGI(TAG, "SWIPE_%s: %s (%d) -> %s (%d)",
             gesture_name, current_name, current_index, next_name, next_index);

    /* Call custom callback if set */
    if (s_page_switch_cb && s_page_switch_cb(target_page, s_page_switch_user_data)) {
        return;
    }

    /* Default page switching */
    ui_bridge_switch_page(target_page);
}

static void ui_bridge_base_container_event_cb(lv_event_t *e)
{
    lv_event_code_t code = lv_event_get_code(e);
    if (code == LV_EVENT_CLICKED) {
#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && DESKBOT_FACE_RASTER
        if (lv_indev_active() && s_gaze_contact.Dragged()) return;
#endif
        auto &app = Application::GetInstance();
        if (app.GetDeviceState() == kDeviceStateStarting &&
            !WifiStation::GetInstance().IsConnected()) {
            static_cast<WifiBoard&>(Board::GetInstance()).ResetWifiConfiguration();
        } else {
            app.ToggleChatState();
        }
    }
}

/* Public API implementation */
void ui_bridge_init(Display *display)
{
    /* Cache display pointer */
    if (display) {
        s_cached_emote_display = dynamic_cast<emote::EmoteDisplay *>(display);
        if (s_cached_emote_display) {
            ESP_LOGI(TAG, "Cached emote display pointer: %p", (void*)s_cached_emote_display);
        }
    }

    /* Create base emote UI container */
    lv_obj_t *scr = lv_scr_act();
    s_base_container = lv_obj_create(scr);
    lv_obj_remove_style_all(s_base_container);
    lv_obj_set_size(s_base_container, DISPLAY_WIDTH, DISPLAY_HEIGHT);
    lv_obj_align(s_base_container, LV_ALIGN_TOP_LEFT, 0, 0);
    lv_obj_set_style_bg_opa(s_base_container, LV_OPA_TRANSP, 0);
    lv_obj_clear_flag(s_base_container, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_clear_flag(s_base_container, LV_OBJ_FLAG_CLICKABLE);  /* Disable click on full screen */

    /* Register base container as default page */
    ui_bridge_register_page(UI_BRIDGE_PAGE_HOME, &s_base_container);
    ui_bridge_switch_page(UI_BRIDGE_PAGE_HOME);  /* Set as default page */

    /* Create center icon container for event monitoring */
    s_center_icon = lv_obj_create(scr);
    lv_obj_remove_style_all(s_center_icon);
    lv_obj_set_size(s_center_icon, DESKBOT_DISPLAY_HOME_CHAT_WIDTH, DESKBOT_DISPLAY_HOME_CHAT_HEIGHT);
    lv_obj_align(s_center_icon, LV_ALIGN_CENTER,
                 DESKBOT_DISPLAY_HOME_CHAT_OFFSET_X, DESKBOT_DISPLAY_HOME_CHAT_OFFSET_Y);
    lv_obj_set_style_bg_opa(s_center_icon, LV_OPA_TRANSP, 0);
    lv_obj_clear_flag(s_center_icon, LV_OBJ_FLAG_SCROLLABLE);
    lv_obj_add_flag(s_center_icon, LV_OBJ_FLAG_CLICKABLE);
    /* Only monitor events on the center icon */
    lv_obj_add_event_cb(s_center_icon, ui_bridge_base_container_event_cb, LV_EVENT_ALL, NULL);

    /* Create main UI (which will register its own pages) */
    SystemInfo::LogHeapPhase("menu-before");
    alarm_create_ui();
    SystemInfo::LogHeapPhase("menu-after");

    ESP_LOGI(TAG, "LVGL display bridge initialized for %dx%d", DISPLAY_WIDTH, DISPLAY_HEIGHT);
}

#ifdef DESKBOT_DISPLAY_LAB_ENABLE
#include "studio_display_lab_input.inc"
#endif
void ui_bridge_attach_gesture_handler(lv_indev_t *indev)
{
    ESP_LOGI(TAG, "Attaching gesture handler to input device: %p", (void*)indev);
    lv_indev_add_event_cb(indev, ui_bridge_gesture_event_cb, LV_EVENT_ALL, NULL);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
    deskbot_display_lab::Attach(indev);
#endif
#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && DESKBOT_FACE_RASTER
    if (esp_lv_adapter_lock(-1) != ESP_OK) return;
    const auto read = lv_indev_get_read_cb(indev);
    if (read && !s_touch_read) {
        s_touch_read = read;
        lv_indev_set_read_cb(indev, ui_bridge_read_gaze);
    }
    esp_lv_adapter_unlock();
#endif
}

bool ui_bridge_register_page(const char *page_id, lv_obj_t **container)
{
    return ui_bridge_register_page_with_cycle(page_id, container, true);
}

bool ui_bridge_register_page_with_cycle(const char *page_id, lv_obj_t **container, bool in_cycle)
{
    return ui_bridge_register_page_with_visibility(page_id, container, in_cycle, nullptr);
}

bool ui_bridge_register_page_with_visibility(const char *page_id, lv_obj_t **container, bool in_cycle,
                                             ui_bridge_page_visibility_cb_t visibility)
{
    if (page_id == NULL) {
        ESP_LOGE(TAG, "Page ID cannot be NULL");
        return false;
    }

    /* Check if already registered */
    ui_bridge_page_node_t *node = s_page_list;
    while (node != NULL) {
        if (node->page_id != NULL && strcmp(node->page_id, page_id) == 0) {
            ESP_LOGW(TAG, "Page container '%s' already registered, updating", page_id);
            node->container = container;
            node->in_cycle = in_cycle;
            node->visibility = visibility;
            return true;
        }
        node = node->next;
    }

    /* Create new node */
    ui_bridge_page_node_t *new_node = (ui_bridge_page_node_t *)malloc(sizeof(ui_bridge_page_node_t));
    if (new_node == NULL) {
        ESP_LOGE(TAG, "Failed to allocate memory for page container node");
        return false;
    }

    new_node->page_id = page_id;
    new_node->container = container;
    new_node->in_cycle = in_cycle;
    new_node->visibility = visibility;
    new_node->next = s_page_list;  /* Insert at head */
    s_page_list = new_node;

    /* Count nodes for logging */
    unsigned int count = 0;
    node = s_page_list;
    while (node != NULL) {
        count++;
        node = node->next;
    }
    ESP_LOGD(TAG, "Registered page: %s (in_cycle: %s, total: %u)",
             page_id ? page_id : "UNKNOWN", in_cycle ? "true" : "false", count);
    return true;
}

void ui_bridge_switch_page(const char *page_id)
{
    if (page_id == NULL) {
        ESP_LOGW(TAG, "Cannot switch to NULL page");
        return;
    }
#if CONFIG_DESKBOT_STUDIO_RUNTIME_SNAPSHOT_ENABLE
    deskbot_studio_runtime::PageTransition studio_transition;
#endif

    /* Update current page state */
    s_current_page = page_id;

#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE
    // Gesture callbacks may still own an outer LVGL lock here. The application
    // queue is the handoff; this UI path never acquires an Emote lock.
    Application::GetInstance().Schedule([other = strcmp(page_id, UI_BRIDGE_PAGE_HOME) != 0] {
        auto* current = dynamic_cast<emote::EmoteDisplay*>(Board::GetInstance().GetDisplay());
        if (current && current->GetEmoteHandle())
            deskbot_role::SetBlocked(current->GetEmoteHandle(), deskbot_role::Block::Menu, other);
    });
#endif
    esp_lv_adapter_lock(-1);
#if CONFIG_DESKBOT_ROLE_PLAYER_ENABLE && DESKBOT_FACE_RASTER
    s_gaze_contact.Cancel();
    deskbot_role::ReleaseGaze();
#endif

    /* Set dummy draw mode for home page */
    lv_display_t *disp = lv_display_get_default();
    bool enable_dummy = (strcmp(page_id, UI_BRIDGE_PAGE_HOME) == 0);
    if (disp != nullptr) {
        esp_lv_adapter_set_dummy_draw(disp, enable_dummy);
    }

    /* Control visibility of all registered containers */
    ui_bridge_page_node_t *node = s_page_list;
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
    bool shown = false;
#endif
    while (node != NULL) {
        lv_obj_t *container = *node->container;
        if (container != NULL) {
            const bool show = node->page_id != NULL && strcmp(node->page_id, page_id) == 0;
            const bool notify_visibility = node->visibility && show == lv_obj_has_flag(container, LV_OBJ_FLAG_HIDDEN);
            if (show) {
                lv_obj_clear_flag(container, LV_OBJ_FLAG_HIDDEN);
#ifdef DESKBOT_DISPLAY_LAB_ENABLE
                shown = true;
#endif
#if CONFIG_DESKBOT_STUDIO_RUNTIME_SNAPSHOT_ENABLE
                studio_transition.SetPage(enable_dummy ? deskbot_studio_runtime::Page::Home
                                                       : deskbot_studio_runtime::Page::Other);
#endif
            } else {
                lv_obj_add_flag(container, LV_OBJ_FLAG_HIDDEN);
            }
            if (notify_visibility) node->visibility(container, show);
        }
        node = node->next;
    }

#ifdef DESKBOT_DISPLAY_LAB_ENABLE
    // The reminder paints its contents after switching the visible page.
    if (shown && strcmp(page_id, PAGE_TIME_UP)) deskbot_display_lab::PageReady(page_id);
#endif
    esp_lv_adapter_unlock();

    /* Refresh emote display if switching to home page */
    if (enable_dummy) {
        ui_bridge_refresh_emote_display();
    }
}

const char *ui_bridge_get_current_page(void)
{
    return s_current_page;
}

void ui_bridge_claim_touch_gesture(void)
{
    if (s_gesture_state.active) s_gesture_state.handled = true;
}

void ui_bridge_set_page_switch_callback(ui_bridge_page_switch_cb_t cb, void *user_data)
{
    s_page_switch_cb = cb;
    s_page_switch_user_data = user_data;
}
