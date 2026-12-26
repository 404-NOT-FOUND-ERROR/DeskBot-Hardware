#include "tool_face.h"
#include <string.h>  /* For strcmp */
#include <esp_log.h>
#include <esp_lv_adapter.h>
#include "alarm_manager.h"
#include "alarm_api.h"
#include "alarm_sleep_24h.h"
#include "shell_page.h"
#ifdef DESKBOT_SAMPLE_PAGES
#include "sip_page.h"
#endif
#if DESKBOT_DEVICE_MEMO_ENABLE
#include "memo_page.h"
#endif
#include "csi_ui/ui/ui.h"
#include "csi_ui/esp_radar_csi.h"

#define TAG "alarm_manager"

using esp_brookesia::apps::RadarCSI;

static constexpr const char* PAGE_SCREEN_W = "SCREEN_W";
static constexpr const char* PAGE_CSI_BEHAV = "CSI_BEHAV";

// ============================================================================
// Type Definitions
// ============================================================================

// ============================================================================
// Static Variables
// ============================================================================

/* UI container objects (main_ui specific) */
static lv_obj_t *container_pomodoro = NULL;
static lv_obj_t *container_sleep = NULL;
static lv_obj_t *container_time_up = NULL;
static lv_obj_t *container_muyu = NULL;
static lv_obj_t *container_shell = nullptr;
#if DESKBOT_DEVICE_MEMO_ENABLE
static lv_obj_t *container_memo = NULL;
#endif
static lv_obj_t *container_screenW = NULL;
static lv_obj_t *container_csi_behav = NULL;


// ============================================================================
// Global Variables
// ============================================================================

void main_ui_switch_page(const char *page_name)
{
    ESP_LOGD(TAG, "Switching to page: %s", page_name);
    ui_bridge_switch_page(page_name);
}

static bool main_ui_page_switch_callback(const char *target_page, void *user_data)
{
    const char *current_page = ui_bridge_get_current_page();
    ESP_LOGI(TAG, "Page switch: %s -> %s", current_page ? current_page : "NULL", target_page ? target_page : "NULL");

    /* Special handling for pomodoro page */
    if (target_page != NULL && strcmp(target_page, PAGE_POMODORO) == 0 &&
            (current_page == NULL || strcmp(current_page, PAGE_POMODORO) != 0)) {
        alarm_start_pomodoro(5);
        return true;  /* Handled, skip default switch */
    }

    /* CSI waveform page lifecycle */
    if (target_page != NULL && strcmp(target_page, PAGE_SCREEN_W) == 0 &&
            (current_page == NULL || strcmp(current_page, PAGE_SCREEN_W) != 0)) {
        RadarCSI *radar = RadarCSI::getInstance();
        if (radar != nullptr) {
            ESP_LOGI(TAG, "Enter SCREEN_W: start CSI pipeline");
            radar->init();
            radar->initCharts();
            radar->resumeDataProcessing();
            radar->startPing();
            radar->startPipeline();
        }
    }

    if (current_page != NULL && strcmp(current_page, PAGE_SCREEN_W) == 0 &&
            (target_page == NULL || strcmp(target_page, PAGE_SCREEN_W) != 0)) {
        RadarCSI *radar = RadarCSI::getInstance();
        if (radar != nullptr) {
            ESP_LOGI(TAG, "Leave SCREEN_W: stop ping");
            radar->stopPing();
        }
    }

    return false;  /* Use default switch */
}

void alarm_create_ui()
{
    lv_obj_t *scr = lv_scr_act();
    deskbot_tool_face::PreloadBackgrounds(scr);
#ifdef DESKBOT_SAMPLE_PAGES
    static lv_obj_t* container_sip = deskbot_sip::CreatePage(scr);
    ui_bridge_register_page_with_visibility(DESKBOT_DISPLAY_SIP_PAGE_ID, &container_sip, true,
                                            deskbot_sip::SetPageVisible);
#endif
    container_shell = deskbot_shell::CreatePage(scr);
    ui_bridge_register_page_with_visibility("SHELL", &container_shell, true, deskbot_shell::SetPageVisible);
    /* Create and register pomodoro container */
    container_pomodoro = alarm_pomodoro_create_with_parent(scr);
    ui_bridge_register_page_with_visibility(PAGE_POMODORO, &container_pomodoro, true, alarm_pomodoro_visible);

    /* Create and register sleep container */
    container_sleep = alarm_sleep_24h_create_with_parent(scr);
    ui_bridge_register_page_with_visibility(PAGE_SLEEP, &container_sleep, true, alarm_sleep_24h_visible);

#if DESKBOT_DEVICE_MEMO_ENABLE
    /* Registration prepends the page between the wooden fish and sleep. */
    container_memo = deskbot_memo::CreatePage(scr);
    ui_bridge_register_page_with_visibility(DESKBOT_DISPLAY_MEMO_PAGE_ID, &container_memo,
        DESKBOT_DISPLAY_MEMO_IN_SWIPE_CYCLE, deskbot_memo::SetPageVisible);
#endif

    /* Create and register muuyu container */
    container_muyu = alarm_muyu_create_with_parent(scr);
    ui_bridge_register_page_with_cycle(PAGE_MUYU, &container_muyu, true);

    /* Create and register time up container */
    container_time_up = alarm_time_up_create_with_parent(scr);
    ui_bridge_register_page_with_visibility(PAGE_TIME_UP, &container_time_up, false, alarm_time_up_visible);

    // /* Create and register CSI pages */
    // container_screenW = ui_ScreenW_screen_init(scr);
    // ui_bridge_register_page_with_cycle(PAGE_SCREEN_W, &container_screenW, true);

    // container_csi_behav = ui_csi_behav_Screen_screen_init(scr);
    // ui_bridge_register_page_with_cycle(PAGE_CSI_BEHAV, &container_csi_behav, true);

    // /* Register page switch callback for custom handling (e.g., pomodoro) */
    // ui_bridge_set_page_switch_callback(main_ui_page_switch_callback, NULL);
}

void alarm_start_pomodoro(int32_t minutes)
{
    if (minutes <= 0) {
        minutes = 5;
    }

    ESP_LOGI(TAG, "Show pomodoro page with %ld minutes", (long)minutes);

    /* Configure pomodoro timer first, then switch page */
    alarm_pomodoro_start_minutes(minutes);
    const char* current = ui_bridge_get_current_page();
    if (!current || strcmp(current, PAGE_TIME_UP)) main_ui_switch_page(PAGE_POMODORO);
}

bool alarm_resume_pomodoro(void)
{
    ESP_LOGI(TAG, "Start pomodoro timer");
    // Voice operates the background timer without navigating away from home.
    int32_t seconds = 0;
    bool running = false;
    if (!alarm_pomodoro_get_status(&seconds, &running)) return false;
    alarm_pomodoro_start();
    return alarm_pomodoro_get_status(&seconds, &running) && running;
}

bool alarm_pause_pomodoro(void)
{
    ESP_LOGI(TAG, "Pause pomodoro timer");
    alarm_pomodoro_pause();
    int32_t seconds = 0;
    bool running = false;
    return alarm_pomodoro_get_status(&seconds, &running) && !running;
}

bool alarm_start_sleep(int32_t end_hour, int32_t end_min)
{
    if (!alarm_sleep_24h_set_end_time(end_hour, end_min)) return false;
    const char* current = ui_bridge_get_current_page();
    if (!current || strcmp(current, PAGE_TIME_UP)) main_ui_switch_page(PAGE_SLEEP);
    return true;
}

bool alarm_get_pomodoro_state(int32_t* seconds, bool* running)
{
    return alarm_pomodoro_get_status(seconds, running);
}

bool alarm_cancel(const char* id)
{
    if (!id) return false;
    if (!strcmp(id, "sleep")) return alarm_sleep_24h_cancel(0);
    if (!strcmp(id, "sleep2")) return alarm_sleep_24h_cancel(1);
    if (!strcmp(id, "pomodoro")) {
        alarm_pomodoro_reset_to_zero();
        return true;
    }
    if (strcmp(id, "all")) return false;
    const bool saved = alarm_sleep_24h_cancel(-1);
    alarm_pomodoro_reset_to_zero();
    return saved;
}
