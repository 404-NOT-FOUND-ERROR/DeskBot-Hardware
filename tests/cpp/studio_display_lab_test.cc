#include <algorithm>
#include <cassert>
#include <cstdio>

#define CONFIG_DESKBOT_STUDIO_DISPLAY_QUERY_ENABLE 1
#define DESKBOT_DISPLAY_LAB_ENABLE 1
#define DESKBOT_N32R16_PROFILE 1
#include "studio_usb_session.h"
#include "deskbot_display_menu_layout.h"
#include "studio_runtime_state.h"

#define UI_BRIDGE_PAGE_HOME "DUMMY"
#define DISPLAY_WIDTH DESKBOT_DISPLAY_SCREEN_WIDTH
#define DISPLAY_HEIGHT DESKBOT_DISPLAY_SCREEN_HEIGHT
#define IRAM_ATTR
#define PAGE_MUYU "MUYU"
#define PAGE_SLEEP "SLEEP"
#define PAGE_POMODORO "POMODORO"
#define PAGE_TIME_UP "TIME_UP"
#define ESP_LOGI(tag, format, ...) std::snprintf(log_line, sizeof(log_line), format, __VA_ARGS__)

enum State { LV_INDEV_STATE_RELEASED, LV_INDEV_STATE_PRESSED };
struct lv_point_t { int x, y; };
struct lv_obj_t { bool hidden; };
struct lv_indev_data_t { lv_point_t point{}; State state = LV_INDEV_STATE_RELEASED; bool continue_reading = false; };
struct lv_indev_t;
using lv_indev_read_cb_t = void (*)(lv_indev_t*, lv_indev_data_t*);
struct lv_indev_t { lv_indev_read_cb_t read; State state = LV_INDEV_STATE_RELEASED; };

static int64_t now_us = 0;
static char log_line[768];
static lv_indev_data_t physical;
static unsigned reset_count = 0;
static void ReadHardware(lv_indev_t*, lv_indev_data_t* data) { *data = physical; }
static lv_indev_read_cb_t lv_indev_get_read_cb(lv_indev_t* input) { return input->read; }
static void lv_indev_set_read_cb(lv_indev_t* input, lv_indev_read_cb_t f) { input->read = f; }
static State lv_indev_get_state(lv_indev_t* input) { return input->state; }
static void lv_indev_reset(lv_indev_t*, lv_obj_t*) { ++reset_count; }
static int64_t esp_timer_get_time() { return now_us; }

struct portMUX_TYPE {};
#define portMUX_INITIALIZER_UNLOCKED {}
static void portENTER_CRITICAL(portMUX_TYPE*) {}
static void portEXIT_CRITICAL(portMUX_TYPE*) {}
static void portENTER_CRITICAL_ISR(portMUX_TYPE*) {}
static void portEXIT_CRITICAL_ISR(portMUX_TYPE*) {}

constexpr auto ESP_OK = 0, LV_OBJ_FLAG_HIDDEN = 1;
static int esp_lv_adapter_lock(uint32_t) { return ESP_OK; }
static void esp_lv_adapter_unlock() {}
static bool lv_obj_has_flag(lv_obj_t* object, int) { return object->hidden; }
class SystemInfo {
public:
    static void LogHeapSample(const char* field, const char* value) {
        std::snprintf(log_line, sizeof(log_line), "memory %s=%s", field, value);
    }
};

static struct { bool active = false, handled = false; } s_gesture_state;
struct PageNode { const char* page_id; lv_obj_t** container; PageNode* next; };
static lv_obj_t home{false}, muyu{true}, memo{true}, alarm{true}, timer{true}, reminder{true};
static lv_obj_t* home_ptr = &home, *muyu_ptr = &muyu, *memo_ptr = &memo;
static lv_obj_t* alarm_ptr = &alarm, *timer_ptr = &timer, *reminder_ptr = &reminder;
static PageNode reminder_node{PAGE_TIME_UP, &reminder_ptr, nullptr};
static PageNode timer_node{PAGE_POMODORO, &timer_ptr, &reminder_node};
static PageNode alarm_node{PAGE_SLEEP, &alarm_ptr, &timer_node};
static PageNode memo_node{DESKBOT_DISPLAY_MEMO_PAGE_ID, &memo_ptr, &alarm_node};
static PageNode menu_node{PAGE_MUYU, &muyu_ptr, &memo_node};
static PageNode home_node{UI_BRIDGE_PAGE_HOME, &home_ptr, &menu_node};
static auto* s_page_list = &home_node;

deskbot_studio_runtime::Snapshot deskbot_runtime;
namespace deskbot_studio_runtime {
Snapshot Read() { return deskbot_runtime; }
}

static bool timer_available = false, timer_reminder = false;
static int timer_starts = 0;

static bool alarm_pomodoro_start_diagnostic_minute() {
    if (!timer_available) return false;
    ++timer_starts;
    return true;
}

static bool alarm_time_up_is_timer_current() { return timer_reminder; }

namespace deskbot_shell {
enum class View { Home, Live, Archive, Count };
static auto shown = View::Count;
bool Showing(View view) { return shown == view; }
}

#include "studio_display_lab_input.inc"

using deskbot_display_lab::Action;

static lv_indev_data_t Poll(lv_indev_t& input) {
    lv_indev_data_t data;
    input.read(&input, &data);
    input.state = data.state;
    return data;
}

int main() {
    using namespace deskbot_studio_session;
    using deskbot_studio_runtime::Phase;
    deskbot_runtime.application = {1, kDeviceStateIdle, Phase::Settled};
    deskbot_runtime.page = {1, 1, Phase::Settled};
    lv_indev_t input{ReadHardware};
    deskbot_display_lab::Attach(&input);
    assert(deskbot_display_lab::Parse("ui.menu-open") == Action::MenuOpen);
    assert(deskbot_display_lab::Parse("ui.generic") == Action::None);
    assert(deskbot_display_lab::QueueTouch(Action::MenuOpen, "touch-test"));
    assert(!deskbot_display_lab::QueueTouch(Action::HomeTap, "busy"));
    auto data = Poll(input);
    assert(data.state == LV_INDEV_STATE_PRESSED && data.point.x < DESKBOT_DISPLAY_SWIPE_EDGE_DEPTH);
    auto start = data.point;
    data = Poll(input);
    assert(data.state == LV_INDEV_STATE_PRESSED && data.point.x - start.x >= DESKBOT_DISPLAY_SWIPE_MIN_DISTANCE);
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED);
    assert(std::strstr(log_line, "menu-open released req=touch-test at_ms=0"));

    input.state = LV_INDEV_STATE_PRESSED;
    assert(deskbot_display_lab::QueueTouch(Action::HomeTap, "physical-release"));
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED);
    assert(std::strstr(log_line, "cancelled req=physical-release"));
    assert(deskbot_display_lab::QueueTouch(Action::HomeTap, "physical-press"));
    assert(Poll(input).state == LV_INDEV_STATE_PRESSED);
    physical = {{120, 110}, LV_INDEV_STATE_PRESSED, false};
    data = Poll(input);
    assert(data.state == LV_INDEV_STATE_RELEASED && data.continue_reading && reset_count == 1);
    data = Poll(input);
    assert(data.state == LV_INDEV_STATE_PRESSED && data.point.x == 120 && data.point.y == 110);
    physical = {};
    Poll(input);

    assert(deskbot_display_lab::QueueTouch(Action::MuyuTap, "wrong-page"));
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "cancelled req=wrong-page"));
    assert(deskbot_display_lab::QueueTouch(Action::HomeTap, "expired"));
    now_us += 760000;
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "cancelled req=expired"));

    Session connection;
    const char key[] = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    assert(connection.Initialize(key, key));
    Request request{};
    std::snprintf(request.target_id, sizeof(request.target_id), "device-%s", key);
    std::snprintf(request.boot_id, sizeof(request.boot_id), "boot-%s", key);
    std::strcpy(request.client_nonce, "session-a");
    std::strcpy(request.request_id, "touch-test");
    std::strcpy(request.operation, "open");
    request.session_null = true;
    char reply[1024];
    assert(connection.Handle(request, 0, reply, sizeof(reply)));
    std::snprintf(request.session_id, sizeof(request.session_id), "session-%s-1", key);
    request.session_null = false;
    std::strcpy(request.operation, "ui.home-tap");
    assert(connection.Handle(request, 300, reply, sizeof(reply)) && std::strstr(reply, "touch_queued"));
    assert(connection.Handle(request, 600, reply, sizeof(reply)) && std::strstr(reply, "touch_already_queued"));
    assert(Poll(input).state == LV_INDEV_STATE_PRESSED);
    std::strcpy(request.operation, "close");
    assert(connection.Handle(request, 900, reply, sizeof(reply)) && std::strstr(reply, "session_closed"));
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "cancelled req=touch-test"));

    assert(deskbot_display_lab::Parse("ui.memo-open") == Action::MemoOpen);
    assert(deskbot_display_lab::Parse("ui.memo-back") == Action::MemoBack);
    assert(deskbot_display_lab::QueueTouch(Action::MemoOpen, "memo-from-home"));
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "cancelled req=memo-from-home"));
    home.hidden = true;
    muyu.hidden = false;
    assert(deskbot_display_lab::QueueTouch(Action::MemoOpen, "memo-open"));
    const auto memo_open = Poll(input);
    assert(memo_open.state == LV_INDEV_STATE_PRESSED && Poll(input).point.x > memo_open.point.x);
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "memo-open released"));
    muyu.hidden = true;
    memo.hidden = false;
    assert(deskbot_display_lab::QueueTouch(Action::MemoBack, "memo-back"));
    const auto memo_back = Poll(input);
    assert(memo_back.state == LV_INDEV_STATE_PRESSED && Poll(input).point.x < memo_back.point.x);
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "memo-back released"));

    const auto swipe = [&input](Action action, bool right) {
        assert(deskbot_display_lab::QueueTouch(action, "swipe"));
        const auto down = Poll(input);
        const auto move = Poll(input);
        assert(down.state == LV_INDEV_STATE_PRESSED && move.state == LV_INDEV_STATE_PRESSED);
        assert(right ? move.point.x > down.point.x : move.point.x < down.point.x);
        assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "released"));
    };
    swipe(Action::AlarmOpen, true);
    memo.hidden = true;
    alarm.hidden = false;
    swipe(Action::TimerOpen, true);
    alarm.hidden = true;
    timer.hidden = false;
    swipe(Action::TimerBack, false);
    timer.hidden = true;
    alarm.hidden = false;
    swipe(Action::AlarmBack, false);

    alarm.hidden = true;
    home.hidden = false;
    assert(deskbot_display_lab::QueueTouch(Action::TimerTest, "busy-timer"));
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "timer-test cancelled"));
    timer_available = true;
    deskbot_runtime.application = {2, kDeviceStateListening, Phase::Settled};
    assert(deskbot_display_lab::QueueTouch(Action::TimerTest, "busy-session"));
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "timer-test cancelled"));
    deskbot_runtime.application = {3, kDeviceStateIdle, Phase::Settled};
    assert(deskbot_display_lab::QueueTouch(Action::TimerTest, "test-minute"));
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "timer-test started"));
    assert(timer_starts == 1);

    home.hidden = true;
    reminder.hidden = false;
    assert(deskbot_display_lab::QueueTouch(Action::ReminderStop, "alarm-reminder"));
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "reminder-stop cancelled"));
    timer_reminder = true;
    assert(deskbot_display_lab::QueueTouch(Action::ReminderStop, "timer-reminder"));
    data = Poll(input);
    assert(data.state == LV_INDEV_STATE_PRESSED && data.point.x == 126 && data.point.y == 274);
    Poll(input);
    assert(Poll(input).state == LV_INDEV_STATE_RELEASED && std::strstr(log_line, "reminder-stop released"));

    deskbot_display_lab::LogMemory("memory-test");
    assert(std::strcmp(log_line, "memory req=memory-test") == 0);

    using namespace deskbot_display_lab;
    reminder.hidden = true;
    deskbot_shell::shown = deskbot_shell::View::Home;
    assert(QueueTouch(Action::ShellLive, "shell-live"));
    data = Poll(input);
    assert(data.state == LV_INDEV_STATE_PRESSED && data.point.x == DISPLAY_WIDTH / 2);
    Poll(input);
    now_us = 1'000'123;
    Poll(input);
    // A transfer submitted before page readiness cannot supply any timestamp.
    deskbot_display_lab_lvgl_submit(3200, true, now_us);
    now_us = 1'010'321;
    PageReady("SHELL_LIVE");
    deskbot_display_lab_lvgl_done();
    LvglRenderStart();
    now_us = 1'015'120;
    deskbot_display_lab_lvgl_submit(20000, false, 1'015'100);
    now_us = 1'020'333;
    deskbot_display_lab_lvgl_done();
    now_us = 1'024'230;
    deskbot_display_lab_lvgl_submit(40000, true, 1'024'200);
    now_us = 1'030'444;
    deskbot_display_lab_lvgl_done();
    PollTiming();
    assert(std::strstr(log_line, "state=completed origin_us=1000123 page_us=1010321 first_us=1020333"));
    assert(std::strstr(log_line, "frame_us=1030444 pixels=60000 blocks=2"));
    assert(std::strstr(log_line, "render_us=1010321 convert_us=1015100 submit_us=1015120"
                                 " swap_total_us=50 lcd_total_us=11427"));

    deskbot_shell::shown = deskbot_shell::View::Live;
    assert(QueueTouch(Action::ShellArchive, "interrupted"));
    Poll(input);
    Poll(input);
    Poll(input);
    PageReady("SHELL_ARCHIVE");
    LvglRenderStart();
    deskbot_display_lab_lvgl_submit(30000, true, now_us);
    PageReady("SLEEP");
    deskbot_display_lab_lvgl_done();
    PollTiming();
    assert(std::strstr(log_line, "req=interrupted page=SHELL_ARCHIVE state=superseded"));
    assert(std::strstr(log_line, "frame_us=0 pixels=0 blocks=0"));

    muyu.hidden = false;
    assert(QueueTouch(Action::MenuBack, "home-full"));
    Poll(input);
    Poll(input);
    Poll(input);
    assert(deskbot_display_lab_gfx_begin() == 0);
    now_us += 200;
    PageReady(UI_BRIDGE_PAGE_HOME);
    const auto token = deskbot_display_lab_gfx_begin();
    assert(token != 0);
    deskbot_display_lab_gfx_done(token, now_us + 20, now_us + 30, 120000, 5);
    assert(deskbot_display_lab_gfx_begin() == token);
    deskbot_display_lab_gfx_done(token, now_us + 40, now_us + 80, DISPLAY_WIDTH * DISPLAY_HEIGHT, 6);
    PollTiming();
    assert(std::strstr(log_line, "req=home-full page=DUMMY state=completed"));
}
