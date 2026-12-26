"""Exercise real memo storage and MCP registration with an in-memory NVS driver."""

import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from firmware.body.scripts import display_menu_layout

ROOT = Path(__file__).resolve().parents[1]
BODY = ROOT / "firmware/body/main"
BOARD = BODY / "boards/esp_vocat"
UI = BOARD / "customer_ui"
CPP = ROOT / "tests/cpp"
CJSON = ROOT / "tests/vendor/studio_catalog/cjson"


class DeviceMemoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("memo_compiler", ROOT / "scripts/test-expression-e1-26-cpp.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        command, kind = helper.find_compiler()
        scratch = ROOT / "tmp"
        scratch.mkdir(exist_ok=True)
        directory = tempfile.TemporaryDirectory(prefix="memo-", dir=scratch)
        cls.addClassCleanup(directory.cleanup)
        cls.output = Path(directory.name)
        cls.exe = cls.output / "memo.exe"
        json_object = cls.output / "json.o"
        cls.cc = [*command, *(["cc"] if kind == "zig-c++" else ["-x", "c"])]
        cls.cxx = [*command, *(["c++"] if kind == "zig-c++" else [])]
        cls.compile(cls.cc + ["-std=c11", "-c", str(CJSON / "cJSON.c"), "-o", str(json_object)])
        includes = [argument for path in (CPP / "memo_stubs", ROOT / "tests/host_stubs", BODY, UI, CJSON)
                    for argument in ("-I", str(path))]
        cls.compile(cls.cxx + ["-std=c++17", "-UNDEBUG", "-Wall", "-Wextra", "-Werror", *includes,
                           str(UI / "memo_store.cc"), str(UI / "memo_tools.cc"),
                           str(CPP / "device_memo_test.cc"),
                           str(json_object), "-o", str(cls.exe)])

    @staticmethod
    def compile(command):
        result = subprocess.run(command, capture_output=True, text=True, timeout=180)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def run_case(self, *arguments):
        result = subprocess.run([str(self.exe), *map(str, arguments)], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_add_and_list_use_the_production_mcp_registration(self):
        self.run_case("voice")
        source = (BOARD / "dev_tools.cc").read_text(encoding="utf-8")
        self.assertIn("deskbot_memo::RegisterTools(mcp_server, is_zh);", source)

    def test_capacity_utf8_and_stable_ids(self):
        self.run_case("limits")

    def test_capacity_reservation_and_write_failures(self):
        self.run_case("failures")

    def test_completion_evicts_only_the_oldest_completed_item(self):
        self.run_case("completion")

    def test_preview_builds_and_exports_the_production_storage_engine(self):
        helper_spec = importlib.util.spec_from_file_location("memo_wasm_builder", ROOT / "scripts/build-preview-wasm.py")
        helper = importlib.util.module_from_spec(helper_spec)
        helper_spec.loader.exec_module(helper)
        result = helper.build(self.output / "memo-store.wasm")
        payload = (self.output / "memo-store.wasm").read_bytes()
        self.assertEqual(result["bytes"], len(payload))
        self.assertLess(len(payload), 16 * 1024)
        self.assertTrue(payload.startswith(b"\x00asm"))
        self.assertIn("memo_rows.h", (UI / "memo_page.cc").read_text(encoding="utf-8"))
        registry = json.loads((ROOT / "contracts/dev-modules.v1.json").read_bytes())
        module = next(item for item in registry["modules"] if item["id"] == "device-memo")
        self.assertEqual(ROOT / module["sources"]["row_order"], UI / "memo_rows.h")

        boots = [
            ["?", "+　", "+" + "字" * 43, "+" + "字" * 42 + "ab",
             *(f"+待办{i}" for i in range(2, 9)), "+ 待办2 ", "+第九条",
             "=14", "=12", "=14", "!1", "+第九条", "+第九条", "-2"],
            ["?", "=04", "-4", "!2", "+拿充电线", "?", "-3", "+暂缓"],
            ["?", "+拿充电线", "-9", "-9"],
        ]
        disk = self.output / "trace.blob"
        native = []
        for boot in boots:
            result = subprocess.run([str(self.exe), "trace", str(disk)], input="\n".join(boot) + "\n",
                                    encoding="utf-8", capture_output=True, check=True, timeout=15)
            native.extend(result.stdout.splitlines())
        browser = subprocess.run(["node", str(ROOT / "tests/memo-replay.cjs"), str(self.output / "memo-store.wasm")],
                                 input=json.dumps(boots), encoding="utf-8", capture_output=True, check=True, timeout=15)
        expected = [op for boot in boots for op in boot if not op.startswith("!")]
        self.assertEqual(len(native), len(expected))
        self.assertEqual(len(browser.stdout.splitlines()), len(native))
        for index, (op, actual, reference) in enumerate(zip(expected, browser.stdout.splitlines(), native)):
            with self.subTest(index=index, operation=op):
                self.assertEqual(actual, reference)
        self.assertIn("4x待办4|2x待办2|", native[15])
        self.assertTrue(any(line.startswith("full:0:8:ok:") for line in native))
        self.assertTrue(any(line.startswith("no_space:0:10:ok:") for line in native))
        self.assertTrue(any(line.startswith("ok:9:11:ok:9o第九条|") for line in native))
        self.assertTrue(any(line.startswith("save_uncertain:0:3:save_uncertain::") for line in native))
        self.assertTrue(any(line.startswith("ok:0:0:ok:10o拿充电线|") for line in native))

    def test_unknown_or_truncated_blob_remains_intact(self):
        self.run_case("corrupt")

    def test_restart_reads_back_only_remaining_notes(self):
        blob = self.output / "notes.blob"
        self.run_case("write", blob)
        self.run_case("reboot", blob)

    def test_speech_progress_watchdog_deadline_and_reset(self):
        test = CPP / "speech_progress_watchdog_test.cc"
        exe = self.output / "speech-progress-watchdog.exe"
        self.compile(self.cxx + ["-std=c++17", "-UNDEBUG", "-Wall", "-Wextra", "-Werror",
                                 "-I", str(BODY), str(test), "-o", str(exe)])
        result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_json_parameters_are_consumed_by_the_production_page(self):
        layout = display_menu_layout.load_layout()
        source = (UI / "memo_page.cc").read_text(encoding="utf-8")
        header = display_menu_layout.header_text(layout)
        self.assertIn("#define DESKBOT_TOOL_ROW_HEIGHT 48", header)
        self.assertIn("lv_obj_set_pos(row, 0, i * DESKBOT_TOOL_ROW_HEIGHT);", source)
        self.assertIn("Place(list, scene::kMemoList);", source)
        self.assertIn("DESKBOT_BIND_MEMO_CANCEL(add_button(scene::kMemoCancel), page);", source)
        self.assertIn("DESKBOT_BIND_MEMO_REMOVE(add_button(scene::kMemoRemove), page);", source)
        self.assertIn("deskbot_tool_face::Button(confirm, spec", source)
        self.assertIn("spec.pressed_opacity", (UI / "tool_face.cc").read_text(encoding="utf-8"))
        self.assertIn("Edit(item->id, false, !item->done);", source)
        self.assertIn("if (visible && generation == request", source)
        # Existing CSI pages include the display header from C.
        (self.output / display_menu_layout.HEADER).write_text(header, encoding="ascii")
        consumer = self.output / "display-layout.c"
        consumer.write_text('#include "deskbot_display_menu_layout.h"\n'
                            '_Static_assert(DESKBOT_DISPLAY_MEMO_IN_SWIPE_CYCLE, "memo registration");\n',
                            encoding="ascii")
        self.compile(self.cc + ["-std=c11", "-c", str(consumer), "-o", str(consumer.with_suffix(".o"))])

    def test_confirmation_touch_uses_migrated_layout_and_rejects_stale_input(self):
        previous = display_menu_layout.load_layout()
        previous["tool_ui"].update(memo_top=124, memo_height=144, memo_width=181)
        previous["tool_scenes"].pop("memo")
        previous["tool_ui"]["memo_face"].pop("confirm_gap")
        previous["tool_ui"]["memo_face"].pop("confirm_inset")

        migrated = display_menu_layout.parse_layout(json.dumps(previous))
        header = self.output / display_menu_layout.HEADER
        header.write_text(display_menu_layout.header_text(migrated), encoding="ascii")
        source = (UI / "memo_page.cc").read_text(encoding="utf-8")
        self.assertIn("if (!AcceptTap(event) || confirm_id) return;", source)
        self.assertIn("lv_obj_add_event_cb(row, RowEvent, LV_EVENT_ALL", source)
        self.assertIn("if (!item || item->id != pressed_id) return;", source)
        guard = re.search(r"^bool AcceptTap\(.*?^}", source, re.S | re.M)[0]
        tool_face = (UI / "tool_face.h").read_text(encoding="utf-8")
        place = re.search(r"^inline void Place\(.*?^}", tool_face, re.S | re.M)[0]
        cc = self.output / "memo-confirm-tap.cc"
        exe = self.output / "memo-confirm-tap.exe"
        cc.write_text(r'''
#include <cassert>
#include "deskbot_display_menu_layout.h"
enum { LV_INDEV_TYPE_POINTER, LV_INDEV_TYPE_OTHER };
struct lv_point_t { int x, y; };
struct lv_indev_t { int kind; lv_point_t point; };
struct lv_obj_t { int x, y, w, h; };
struct lv_event_t { lv_indev_t* input; lv_obj_t* target; };
bool visible = true;
bool pending = false;
lv_indev_t* lv_event_get_indev(lv_event_t* event) { return event->input; }
int lv_indev_get_type(lv_indev_t* input) { return input->kind; }
void lv_indev_get_point(lv_indev_t* input, lv_point_t* point) { *point = input->point; }
lv_obj_t* lv_event_get_current_target_obj(lv_event_t* event) { return event->target; }
void lv_obj_set_pos(lv_obj_t* obj, int x, int y) { obj->x = x; obj->y = y; }
void lv_obj_set_size(lv_obj_t* obj, int w, int h) { obj->w = w; obj->h = h; }
bool lv_obj_hit_test(lv_obj_t* target, const lv_point_t* point) {
    return point->x >= target->x && point->x < target->x + target->w &&
           point->y >= target->y && point->y < target->y + target->h;
}
''' + place + "\n" + guard + r'''
int main() {
    lv_obj_t cancel{}, remove{};
    Place(&cancel, deskbot_tool_scene::kMemoCancel);
    Place(&remove, deskbot_tool_scene::kMemoRemove);
    lv_indev_t input{LV_INDEV_TYPE_POINTER, {101, 220}};
    lv_event_t event{&input, &cancel};
    assert(AcceptTap(&event));
    input.point = {174, 267};
    assert(AcceptTap(&event));
    input.point = {175, 220};
    assert(!AcceptTap(&event));
    input.point = {125, 280};
    assert(!AcceptTap(&event));

    event.target = &remove;
    input.point = {185, 220};
    assert(AcceptTap(&event));
    input.point = {258, 267};
    assert(AcceptTap(&event));
    input.point = {259, 220};
    assert(!AcceptTap(&event));
    input.point = {235, 280};
    assert(!AcceptTap(&event));
    input.point = {200, 240};
    visible = false;
    assert(!AcceptTap(&event));
    visible = true;
    pending = true;
    assert(!AcceptTap(&event));
    pending = false;
    input.kind = LV_INDEV_TYPE_OTHER;
    assert(!AcceptTap(&event));
}
''', encoding="utf-8")
        self.compile(self.cxx + ["-std=c++17", "-UNDEBUG", "-Wall", "-Wextra", "-Werror",
                                 "-I", str(self.output), str(cc), "-o", str(exe)])
        subprocess.run([str(exe)], check=True, timeout=15)

    def test_shared_button_keeps_geometry_children_and_independent_pressed_styles(self):
        layout = display_menu_layout.load_layout()
        (self.output / display_menu_layout.HEADER).write_text(
            display_menu_layout.header_text(layout), encoding="ascii")
        header = (UI / "tool_face.h").read_text(encoding="utf-8")
        source = (UI / "tool_face.cc").read_text(encoding="utf-8")
        functions = "\n".join((
            re.search(r"^inline void Place\(.*?^}", header, re.S | re.M)[0],
            re.search(r"^void Pill\(.*?^}", source, re.S | re.M)[0],
            re.search(r"^lv_obj_t\* Button\(.*?^}", source, re.S | re.M)[0],
        ))
        cc = self.output / "tool-button.cc"
        exe = self.output / "tool-button.exe"
        cc.write_text(r'''
#include <cassert>
#include <cstdint>
#include <vector>
#include "deskbot_display_menu_layout.h"
using lv_opa_t = uint8_t;
enum { LV_OPA_COVER = 255, LV_RADIUS_CIRCLE = 32767, LV_PART_MAIN = 0,
       LV_STATE_PRESSED = 1, LV_OBJ_FLAG_CLICKABLE = 2, LV_OBJ_FLAG_SCROLLABLE = 4,
       LV_EVENT_PRESSED = 10, LV_EVENT_RELEASED, LV_EVENT_PRESS_LOST, LV_EVENT_ALL };
struct lv_style_t { unsigned opacity = 255; };
struct lv_obj_t;
struct lv_event_t { int code; void* user; };
struct lv_obj_t {
    int x = 0, y = 0, w = 0, h = 0;
    unsigned flags = LV_OBJ_FLAG_CLICKABLE | LV_OBJ_FLAG_SCROLLABLE, state = 0;
    int opacity = -1;
    lv_obj_t* parent = nullptr;
    lv_style_t* pressed = nullptr;
    void (*handler)(lv_event_t*) = nullptr;
    void* user = nullptr;
    std::vector<lv_obj_t*> children;
    ~lv_obj_t() { for (auto* child : children) delete child; }
};
void lv_style_init(lv_style_t* style) { *style = {}; }
void lv_style_set_bg_opa(lv_style_t*, unsigned) {}
void lv_style_set_radius(lv_style_t*, int) {}
void lv_style_set_opa(lv_style_t* style, unsigned opacity) { style->opacity = opacity; }
void lv_obj_remove_style_all(lv_obj_t*) {}
void lv_obj_add_style(lv_obj_t* object, lv_style_t* style, unsigned state) {
    if (state == LV_STATE_PRESSED) object->pressed = style;
}
void lv_obj_set_style_opa(lv_obj_t* object, unsigned opacity, unsigned) { object->opacity = opacity; }
unsigned lv_color_hex(unsigned value) { return value; }
void lv_obj_set_style_bg_color(lv_obj_t*, unsigned, unsigned) {}
void lv_obj_remove_flag(lv_obj_t* object, unsigned flag) { object->flags &= ~flag; }
void lv_obj_add_state(lv_obj_t* object, unsigned state) { object->state |= state; }
void lv_obj_remove_state(lv_obj_t* object, unsigned state) { object->state &= ~state; }
void lv_obj_set_pos(lv_obj_t* object, int x, int y) { object->x = x; object->y = y; }
void lv_obj_set_size(lv_obj_t* object, int w, int h) { object->w = w; object->h = h; }
lv_obj_t* lv_obj_create(lv_obj_t* parent) {
    auto* object = new lv_obj_t;
    object->parent = parent;
    parent->children.push_back(object);
    return object;
}
lv_obj_t* lv_button_create(lv_obj_t* parent) { return lv_obj_create(parent); }
void lv_obj_center(lv_obj_t* object) {
    object->x = (object->parent->w - object->w) / 2;
    object->y = (object->parent->h - object->h) / 2;
}
lv_obj_t* Label(lv_obj_t* parent, const char*, unsigned) {
    auto* object = lv_obj_create(parent);
    object->flags = 0;
    return object;
}
void lv_obj_add_event_cb(lv_obj_t* object, void (*handler)(lv_event_t*), int, void* user) {
    object->handler = handler;
    object->user = user;
}
void* lv_event_get_user_data(lv_event_t* event) { return event->user; }
int lv_event_get_code(lv_event_t* event) { return event->code; }
lv_obj_t* Button(lv_obj_t*, const deskbot_tool_scene::Object&, unsigned, unsigned, int = 0);
''' + functions + r'''
int main() {
    lv_obj_t page;
    auto spec = deskbot_tool_scene::kMemoCancel;
    spec.pressed_opacity = 199;
    auto* memo = Button(&page, spec, 1, 2);
    auto* clock = Button(&page, deskbot_tool_scene::kTimerRun, 3, 4,
                         DESKBOT_TOOL_CLOCK_SURFACE_HEIGHT);
    auto zero_spec = spec;
    zero_spec.pressed_opacity = 0;
    auto* zero = Button(&page, zero_spec, 1, 2);
    assert(memo->x == spec.x && memo->y == spec.y && memo->w == spec.w && memo->h == spec.h);
    assert(memo->flags & LV_OBJ_FLAG_CLICKABLE);
    assert(memo->children.size() == 1 && clock->children.size() == 2);
    auto* clock_surface = clock->children[0];
    assert(!(clock_surface->flags & LV_OBJ_FLAG_CLICKABLE));
    assert(clock_surface->h == DESKBOT_TOOL_CLOCK_SURFACE_HEIGHT);
    assert(clock_surface->y == (clock->h - clock_surface->h) / 2);
    assert(memo->opacity == 199);
    assert(clock_surface->opacity == -1 && clock_surface->pressed->opacity == 178);
    assert(zero->opacity == 0);
    for (auto* button : {clock}) {
        lv_event_t event{LV_EVENT_PRESSED, button->user};
        button->handler(&event);
        assert(button->children[0]->state == LV_STATE_PRESSED);
        event.code = LV_EVENT_RELEASED;
        button->handler(&event);
        assert(button->children[0]->state == 0);
        event.code = LV_EVENT_PRESSED;
        button->handler(&event);
        event.code = LV_EVENT_PRESS_LOST;
        button->handler(&event);
        assert(button->children[0]->state == 0);
    }
}
''', encoding="utf-8")
        self.compile(self.cxx + ["-std=c++17", "-UNDEBUG", "-Wall", "-Wextra", "-Werror",
                                 "-I", str(self.output), str(cc), "-o", str(exe)])
        subprocess.run([str(exe)], check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
