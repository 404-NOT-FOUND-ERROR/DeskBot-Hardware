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
                           str(UI / "memo_store.cc"), str(UI / "memo_tools.cc"), str(CPP / "device_memo_test.cc"),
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


if __name__ == "__main__":
    unittest.main()
