"""The SIP sample runs production state and NVS operations against a small in-memory driver."""

import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from firmware.body.scripts import display_menu_layout as layout
from scripts.build_recipes import load_recipes

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "firmware/body/main/boards/esp_vocat/customer_ui"


class SipCounterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("sip_compiler", ROOT / "scripts/test-expression-e1-26-cpp.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        command, kind = helper.find_compiler()
        scratch = ROOT / "tmp"
        scratch.mkdir(exist_ok=True)
        directory = tempfile.TemporaryDirectory(prefix="sip-", dir=scratch)
        cls.addClassCleanup(directory.cleanup)
        cls.exe = Path(directory.name) / "sip.exe"
        subprocess.run([*command, *(["c++"] if kind == "zig-c++" else []),
                        "-std=c++17", "-UNDEBUG", "-Wall", "-Wextra", "-Werror",
                        "-I", str(ROOT / "tests/cpp/sip_stubs"), "-I", str(UI),
                        str(ROOT / "tests/cpp/sip_counter_test.cc"), "-o", str(cls.exe)],
                       cwd=ROOT, check=True, timeout=180)

    def run_case(self, name):
        subprocess.run([str(self.exe), name], check=True, timeout=15)

    def test_short_click_undo_and_bounds(self):
        self.run_case("tap")

    def test_drag_back_lost_press_and_page_exit(self):
        self.run_case("cancel")
        page = (UI / "sip_page.cc").read_text(encoding="utf-8")
        self.assertIn("case LV_EVENT_PRESS_LOST:", page)
        self.assertIn("case LV_EVENT_LONG_PRESSED:", page)
        self.assertIn("counter.Cancel();", page.split("void SetPageVisible(")[1])

    def test_independent_nvs_restore_and_invalid_data(self):
        self.run_case("storage")

    def test_storage_failures_keep_the_previous_record(self):
        self.run_case("failure")

    def test_rapid_taps_and_pending_write_survive_failure_without_ui_callback(self):
        self.run_case("queue")

    def test_sample_registration_and_shared_widgets(self):
        original = layout.load_layout()
        self.assertEqual([p["id"] for p in original["scenes"] if p["in_swipe_cycle"]],
                         ["DUMMY", "MUYU", "MEMO", "SLEEP", "POMODORO", "SHELL"])
        self.assertEqual([p["id"] for p in original["sample_pages"]], ["SIP"])
        self.assertEqual([key for key, recipe in load_recipes().items() if recipe["features"].get("sample_pages")],
                         ["offline-ci"])
        code = (UI / "alarm_manager.cc").read_text(encoding="utf-8")
        guard = code.split("void alarm_create_ui()")[1].split("#ifdef DESKBOT_SAMPLE_PAGES")[1].split("#endif")[0]
        self.assertIn("DESKBOT_DISPLAY_SIP_PAGE_ID", guard)
        self.assertIn("deskbot_sip::SetPageVisible", guard)
        self.assertLess(code.index("deskbot_sip::CreatePage"), code.index("deskbot_shell::CreatePage"))
        self.assertEqual(original["backgrounds"]["max_bytes"], 1296000)
        self.assertEqual(len(original["backgrounds"]["resources"]), 5)
        self.assertIn("BackgroundKind::Timer", (UI / "sip_page.cc").read_text(encoding="utf-8"))
        header = layout.header_text(original)
        self.assertIn('"SIP"', header)
        for button, handler in [("add", "AddCup"), ("undo", "UndoCup")]:
            self.assertEqual(original["tool_scenes"]["sip"][button]["component"], "pill_button")
            self.assertIn(f"DESKBOT_BIND_SIP_{button.upper()}(object, page) lv_obj_add_event_cb((object), "
                          f"{handler}, LV_EVENT_ALL, nullptr)", header)

    def test_v7_migration_and_rejection_of_invalid_controls(self):
        old = layout.load_layout()
        old.pop("sample_pages")
        old["tool_ui"].pop("sip")
        old["tool_scenes"].pop("sip")
        old["tool_ui"]["clock"]["action_width"] = 100
        data = layout.parse_layout(json.dumps(old))
        specs = layout.tool_scenes.compile_scenes(data)["sip"]
        self.assertEqual(specs["add"]["rect"][2], 100)
        for change in (
            lambda d: d["tool_scenes"]["sip"]["undo"]["event"].update(handler="AddCup"),
            lambda d: d["tool_scenes"]["sip"]["add"].update(rect=specs["undo"]["rect"]),
            lambda d: d["tool_scenes"]["sip"]["add"].update(rect=[0, 0, 50, 50]),
            lambda d: d["tool_ui"]["sip"].update(max_cups=0),
            lambda d: d["sample_pages"][0].update(source="customer_ui/alarm_muyu.cc"),
        ):
            current = layout.load_layout()
            change(current)
            with self.assertRaises(ValueError):
                layout.parse_layout(json.dumps(current))
