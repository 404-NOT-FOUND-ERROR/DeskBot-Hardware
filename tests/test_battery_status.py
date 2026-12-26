"""Exercise the board's battery path with a simulated I2C gauge and GFX widgets."""
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "firmware/body/main"
BOARD = MAIN / "boards/esp_vocat"


def section(path, start, end=None):
    source = path.read_text(encoding="utf-8")
    begin = source.index(start)
    return source[begin:source.index(end, begin) if end else None]


class BatteryTests(unittest.TestCase):
    def test_reading_staleness_recovery_and_standby_ownership(self):
        harness = r"""
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include "battery_state.h"
constexpr int ESP_OK = 0;
int64_t now = 10000;
int64_t esp_timer_get_time() { return now; }
#define ESP_LOGI(...)
#define ESP_LOGD(...)
#define pdMS_TO_TICKS(n) (n)
#define portENTER_CRITICAL(mux)
#define portEXIT_CRITICAL(mux)
void vTaskDelay(int ticks) { now += ticks * 1000; }
constexpr int kTimeoutMs = 50;
unsigned values[256]{};
int unavailable = -1;
int i2c_master_transmit(int, const uint8_t* data, size_t n, int ms) {
    assert(ms > 0 && n == 3 && !data[0] && data[1] == 1 && !data[2]);
    return 0;
}
int i2c_master_transmit_receive(int, const uint8_t* reg, size_t n, uint8_t* data, size_t len, int ms) {
    assert(n == 1 && len == 2 && ms > 0);
    if (*reg == unavailable) return -1;
    data[0] = values[*reg] & 255;
    data[1] = values[*reg] >> 8;
    return 0;
}
class Charge {
public:
    int device_ = 0;
    deskbot_battery::Sample latest_{};
    bool ReadWord(uint8_t, uint16_t&);
    bool Identify();
    deskbot_battery::Sample SampleGauge();
    bool GetBatteryLevel(int&, bool&, bool&);
};
class Board : public Charge {
public:
    static Board& GetInstance() { static Board b; return b; }
};
"""
        harness += section(BOARD / "charge.cc", "bool Charge::ReadWord", "void Charge::TaskFunction")
        harness += section(BOARD / "charge.cc", "bool Charge::GetBatteryLevel")
        harness += r"""
struct gfx_image_header_t { uint32_t id; };
struct gfx_image_dsc_t { gfx_image_header_t header; const uint8_t* data; size_t data_size; };
struct icon_data_t { const void* data; size_t size; };
struct Object { bool visible; std::string text; const gfx_image_dsc_t* image; };
Object clock_obj{}, label{}, status{}, bolt{};
using emote_handle_t = int;
constexpr const char *EMT_DEF_ELEM_CLOCK_LABEL = "clock", *EMT_DEF_ELEM_BAT_LEFT_LABEL = "level",
                     *EMT_DEF_ELEM_STATUS_ICON = "status", *EMT_DEF_ELEM_CHARGE_ICON = "charge";
Object* emote_get_obj_by_name(int, const char* key) {
    if (!strcmp(key, "clock")) return &clock_obj;
    if (!strcmp(key, "level")) return &label;
    if (!strcmp(key, "status")) return &status;
    assert(!strcmp(key, "charge"));
    return &bolt;
}
int lock_depth = 0;
int emote_lock(int) { ++lock_depth; return 0; }
void emote_unlock(int) { assert(--lock_depth == 0); }
int emote_get_icon_data_by_name(int, const char* name, icon_data_t** icon) {
    static const uint32_t data[2][2] = {{10,0}, {20,0}};
    static icon_data_t icons[] = {{data[0],8},{data[1],8}};
    *icon = &icons[!strcmp(name, "battery_charge")];
    return ESP_OK;
}
bool gfx_obj_get_visible(Object* obj) { return obj->visible; }
void gfx_obj_set_visible(Object* obj, bool visible) { assert(lock_depth); obj->visible = visible; }
int gfx_img_set_src(Object* obj, gfx_image_dsc_t* image) { obj->image = image; return 0; }
void gfx_label_set_text(Object* obj, const char* text) { obj->text = text; }
constexpr char EMOTE_MGR_EVT_IDLE[] = "idle";
void emote_set_event_msg(int, const char* event, const char*) {
    assert(lock_depth);
    label.visible = bolt.visible = false;
    clock_obj.visible = !strcmp(event, "idle");
    status.visible = !clock_obj.visible;
    status.text = event;
}
constexpr int kDeviceStateIdle = 1;
struct Application {
    static Application& GetInstance() { static Application app; return app; }
    int state = kDeviceStateIdle;
    int GetDeviceState() const { return state; }
};
"""
        harness += section(BOARD / "battery_display.h", "namespace deskbot_battery")
        harness += section(BOARD / "battery_display.cc", "namespace deskbot_battery")
        harness += r"""
#define CONFIG_BOARD_TYPE_ESP_VOCAT 1
struct EmoteDisplay {
    int emote_handle_ = 1;
    deskbot_battery::Indicator battery_;
    int64_t notification_until_us_ = 0;
    void StatusEvent(const char*, const char* = nullptr, int = 0);
    void UpdateStatusBar(bool = false);
};
"""
        display = MAIN / "display/emote_display.cc"
        harness += section(display, "void EmoteDisplay::StatusEvent", "void EmoteDisplay::SetChatMessage")
        harness += section(display, "void EmoteDisplay::UpdateStatusBar", "void EmoteDisplay::SetPowerSaveMode")
        harness += r"""
int main() {
    auto& board = Board::GetInstance();
    EmoteDisplay display;
    auto sample = [&](int level, int flags, int ma, int voltage=3800) {
        values[0x08] = voltage; values[0x0a] = flags; values[0x0c] = ma; values[0x2c] = level;
        board.latest_ = board.SampleGauge();
        display.UpdateStatusBar();
    };
    auto missing = [&] {
        assert(label.visible && label.text == "--" && !bolt.visible && !status.visible);
    };
    assert(!board.Identify());
    values[0x40] = 0x0220;
    assert(board.Identify());
    assert(deskbot_battery::Decode(0x1234,3800,8,10,70,now).level == -1);
    display.StatusEvent("idle");
    missing();
    sample(0, 9, -40);
    assert(label.text == "0" && board.latest_.discharging && !bolt.visible);
    sample(74, 8, 130);
    assert(label.text == "74" && bolt.visible && status.visible);
    assert(status.image->header.id == 10 && bolt.image->header.id == 20);
    sample(74, 8, -30);
    assert(!bolt.visible && board.latest_.discharging);
    sample(74, 8|256, 10);
    assert(!bolt.visible);
    sample(100, 8|512, 1);
    assert(!bolt.visible && label.text == "100" && status.visible);
    sample(99, 8, 0);
    assert(!bolt.visible);
    sample(74, 8, 120, 6000); missing();
    sample(74, 0, 120); missing();
    sample(101, 8, 120); missing();
    for (int reg : {0x08, 0x0a, 0x0c, 0x2c}) {
        unavailable = reg; sample(74, 8, 100); missing();
    }
    unavailable = -1;
    sample(47, 8, 255);
    now += 5000000; display.UpdateStatusBar();
    assert(label.text == "47" && bolt.visible);
    ++now; display.UpdateStatusBar(); missing();
    display.StatusEvent("listen");
    sample(65, 8, 200);
    assert(!label.visible && !bolt.visible && status.visible && status.text == "listen");
    display.StatusEvent("idle");
    assert(label.text == "65" && bolt.visible);
    display.StatusEvent("notice", "network", 1000);
    now += 999999; display.UpdateStatusBar();
    assert(!label.visible && status.text == "notice");
    ++now; display.UpdateStatusBar();
    assert(label.visible && label.text == "65" && bolt.visible);
    display.StatusEvent("notice", "network", 1000);
    display.StatusEvent("speech");
    now += 2000000; display.UpdateStatusBar();
    assert(!label.visible && !bolt.visible && status.text == "speech" && !lock_depth);
}
"""
        command, kind = runpy.run_path(str(ROOT / "scripts/test-expression-e1-26-cpp.py"))["find_compiler"]()
        with tempfile.TemporaryDirectory() as tmp:
            test = Path(tmp) / "battery.cc"
            binary = Path(tmp) / "battery.exe"
            test.write_text(harness, encoding="utf-8")
            subprocess.run([*command, *(["c++"] if kind == "zig-c++" else []), "-std=c++17", "-UNDEBUG",
                            "-I", str(BOARD), str(test), "-o", str(binary)], check=True, timeout=180)
            subprocess.run([str(binary)], check=True, timeout=10)
