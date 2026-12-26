"""Validate the canonical display scene and the LVGL consumers."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from protocol import lvgl_psram_heap

from firmware.body.scripts import display_menu_layout as layout
from scripts.display_menu_preview import read_home_resources


ROOT = Path(__file__).resolve().parents[1]
BODY = ROOT / "firmware/body"
BOARD = BODY / "main/boards/esp_vocat"


class DisplayMenuLayoutTests(unittest.TestCase):
    def test_n32r16_lvgl_allocator_prefers_psram_and_preserves_fallback(self):
        original = b"#include <stdlib.h>\nreturn malloc(size);\nreturn realloc(p, new_size);\nfree(p);\n"
        patched = lvgl_psram_heap.patch(original)
        self.assertIn(b"#include <esp_heap_caps.h>", patched)
        self.assertIn(b"heap_caps_malloc_prefer(size, 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT, MALLOC_CAP_DEFAULT)", patched)
        self.assertIn(b"heap_caps_realloc_prefer(p, new_size, 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT, MALLOC_CAP_DEFAULT)", patched)
        self.assertIn(b"free(p);", patched)
        with self.assertRaises(ValueError):
            lvgl_psram_heap.patch(original.replace(b"malloc(size)", b"calloc(1, size)"))

    def test_canonical_layout_is_strict_and_matches_board(self):
        value = layout.load_layout()
        self.assertEqual(value["screen"], {"width": 360, "height": 360})
        self.assertEqual(value["home"]["chat_width"], 100)
        self.assertEqual(value["swipe"]["min_distance"], 30)
        header = layout.header_text(value)
        self.assertIn("#define DESKBOT_DISPLAY_HOME_CHAT_WIDTH 100\n", header)
        self.assertIn("#define DESKBOT_DISPLAY_MUYU_IMAGE_SCALE 150\n", header)
        self.assertIn("#define DESKBOT_TOOL_CLOCK_READOUT_Y 102\n", header)
        self.assertIn("#define DESKBOT_TOOL_CLOCK_ACTION_Y 242\n", header)
        self.assertIn("#define DESKBOT_TOOL_CLOCK_TOUCH_SIZE 48\n", header)
        self.assertIn("#define DESKBOT_TOOL_CLOCK_TIMER_ACCENT 0x83c5ff\n", header)
        self.assertIn("#define DESKBOT_TOOL_CLOCK_ALARM_ACCENT 0xffc487\n", header)
        self.assertIn("kClockTimerBackground[]", header)
        self.assertIn("kClockAlarmBackground[]", header)

    def test_scene_index_matches_lvgl_page_registration(self):
        scenes = layout.load_layout()["scenes"]
        registered = (BOARD / "customer_ui/alarm_manager.cc").read_text(encoding="utf-8")
        calls = re.findall(r"^\s*ui_bridge_register_page_with_(?:cycle|visibility)\("
                           r'(PAGE_\w+|DESKBOT_DISPLAY_MEMO_PAGE_ID|"SHELL"), &\w+,\s*'
                           r"(true|false|DESKBOT_DISPLAY_MEMO_IN_SWIPE_CYCLE)", registered, re.MULTILINE)
        header = layout.header_text(layout.load_layout())
        self.assertIn('#define DESKBOT_DISPLAY_MEMO_PAGE_ID "MEMO"', header)
        self.assertIn("#define DESKBOT_DISPLAY_MEMO_IN_SWIPE_CYCLE 1", header)
        menu_pages = [(name.removeprefix("PAGE_") if name.startswith("PAGE_") else
                       "SHELL" if name == '"SHELL"' else "MEMO", enabled != "false")
                      for name, enabled in calls]
        bridge = (BOARD / "ui_bridge.cc").read_text(encoding="utf-8")
        self.assertLess(bridge.index("ui_bridge_register_page(UI_BRIDGE_PAGE_HOME"), bridge.index("alarm_create_ui();"))
        self.assertIn("new_node->next = s_page_list;", bridge)
        # LVGL prepends each registration. The home page follows the last timer in the cycle.
        self.assertEqual([scene["id"] for scene in scenes if scene["in_swipe_cycle"]],
                         ["DUMMY", *[name for name, enabled in reversed(menu_pages) if enabled]])
        self.assertEqual([scene["id"] for scene in scenes if not scene["in_swipe_cycle"]],
                         [name for name, enabled in menu_pages if not enabled])
        for scene in scenes:
            self.assertTrue((BOARD / scene["source"]).is_file(), scene["id"])

    def test_tool_scene_coordinates_events_and_state_masks_share_one_source(self):
        value = layout.load_layout()
        value["tool_ui"]["clock"].update(action_y=250, action_width=100)
        value["tool_ui"].update(memo_top=124, memo_height=144, memo_width=181)
        value["tool_scenes"]["shell_home"]["recognition"]["rect"] = [130, 267, 100, 48]
        value["tool_scenes"]["woodfish"]["strike"]["rect"] = [104, 96, 160, 140]
        compiled = layout.tool_scenes.compile_scenes(value)
        self.assertEqual(compiled["timer"]["run"]["rect"], [130, 250, 100, 48])
        self.assertEqual(compiled["shell_home"]["recognition"]["rect"], [130, 267, 100, 48])
        self.assertEqual(compiled["memo"]["list"]["rect"], [90, 124, 181, 144])
        self.assertEqual(compiled["memo"]["cancel"]["rect"], [101, 220, 74, 48])
        self.assertEqual(compiled["memo"]["remove"]["rect"], [185, 220, 74, 48])
        self.assertEqual(compiled["reminder"]["dismiss"]["rect"], [76, 250, 100, 48])
        self.assertEqual(compiled["timer"]["run"]["component"], "pill_button")
        self.assertEqual(compiled["timer"]["run"]["pressed_opacity"], 178)
        header = layout.header_text(value)
        self.assertIn('kShellHomeRecognition = {130, 267, 100, 48,', header)
        self.assertIn('kWoodfishStrike = {104, 96, 160, 140,', header)
        self.assertIn('kMemoCancel = {101, 220, 74, 48,', header)
        self.assertIn('kMemoRemove = {185, 220, 74, 48,', header)
        self.assertIn('DESKBOT_BIND_MEMO_CANCEL(object, page) lv_obj_add_event_cb((object), CancelDelete, LV_EVENT_CLICKED, nullptr)', header)
        self.assertIn('DESKBOT_BIND_MEMO_REMOVE(object, page) lv_obj_add_event_cb((object), ConfirmDelete, LV_EVENT_CLICKED, nullptr)', header)
        self.assertIn('kReminderDismiss = {76, 250, 100, 48,', header)
        self.assertIn('DESKBOT_BIND_TIMER_MODE_RIGHT(object, page) lv_obj_add_event_cb((object), Mode, LV_EVENT_SHORT_CLICKED, (page))', header)
        self.assertIn('kTimerReset = {238, 250, 48, 48, "\\uf021", false, 6, 178}', header)
        self.assertLess(header.index('#ifdef __cplusplus'), header.index('namespace deskbot_tool_scene'))
        preview = (ROOT / "scripts/display_menu_preview.py").read_text("utf-8")
        self.assertIn('"compiled_scenes": compile_scenes(layout)', preview)
        diagnostic = (BOARD / "studio_display_lab_input.inc").read_text("utf-8")
        self.assertIn('center(deskbot_tool_scene::kShellLiveArchive)', diagnostic)
        self.assertIn('center(deskbot_tool_scene::kReminderDismiss)', diagnostic)
        face_source = (BOARD / "customer_ui/clock_face.cc").read_text("utf-8")
        self.assertIn("const scene::Object spec{DESKBOT_DISPLAY_SCREEN_WIDTH / 2 - width / 2 + center_offset,",
                      face_source)

    def test_shared_button_component_drives_memo_pomodoro_and_previous_layouts(self):
        current = layout.load_layout()
        button_objects = [
            spec for objects in current["tool_scenes"].values()
            for spec in objects.values() if spec["type"] == "button"
        ]
        self.assertGreaterEqual(len(button_objects), 10)
        self.assertTrue(all(spec["component"] == "pill_button" for spec in button_objects))

        changed = json.loads(json.dumps(current))
        changed["tool_ui"]["clock"].update(action_y=250, action_width=100)
        changed["tool_ui"].update(memo_top=124, memo_height=144, memo_width=181)
        changed["shared"]["components"]["pill_button"]["style"]["pressed_opacity"] = 199
        scenes = layout.tool_scenes.compile_scenes(changed)
        self.assertEqual(scenes["memo"]["cancel"]["pressed_opacity"], 199)
        self.assertEqual(scenes["timer"]["run"]["pressed_opacity"], 199)
        header = layout.header_text(changed)
        self.assertIn("#define DESKBOT_TOOL_PILL_PRESSED_OPACITY 199", header)
        self.assertIn('kMemoCancel = {101, 220, 74, 48, ' + json.dumps("取消") + ', false, 15, 199}', header)
        self.assertIn('kTimerRun = {130, 250, 100, 48, "", true, 15, 199}', header)

        previous = json.loads(layout.LAYOUT.read_bytes())
        previous["shared"]["components"] = {}
        for objects in previous["tool_scenes"].values():
            for spec in objects.values():
                spec.pop("component", None)
        migrated = layout.parse_layout(json.dumps(previous))
        self.assertEqual(migrated["shared"]["components"]["pill_button"]["type"], "button")
        self.assertEqual(layout.tool_scenes.compile_scenes(migrated)["memo"]["cancel"]["component"],
                         "pill_button")

    def test_tool_scenes_reject_unknown_coordinates_events_and_cache_budget(self):
        for change in (
            lambda data: data["tool_scenes"]["woodfish"]["strike"].update(rect=[0, 0, 361, 140]),
            lambda data: data["tool_scenes"]["woodfish"]["strike"].update(rect=["__import__('os')", 0, 160, 140]),
            lambda data: data["tool_scenes"]["timer"].pop("run"),
            lambda data: data["tool_scenes"]["timer"]["run"]["event"].update(handler="OpenLive"),
            lambda data: data["tool_scenes"]["timer"]["reset"].update(show=["missing"]),
            lambda data: data["tool_scenes"]["shell_home"]["recognition"].update(next="shell_archive"),
            lambda data: data["tool_scenes"]["timer"]["run"].update(component="missing_button"),
            lambda data: data["tool_scenes"]["memo"]["remove"].update(rect=data["tool_scenes"]["memo"]["cancel"]["rect"]),
            lambda data: data["tool_scenes"]["memo"]["cancel"]["event"].update(handler="ConfirmDelete"),
            lambda data: data["backgrounds"].update(max_bytes=1296001),
            lambda data: data["backgrounds"]["resources"][0].update(source_size=360),
        ):
            value = layout.load_layout()
            change(value)
            with self.subTest(change=change), self.assertRaises(ValueError):
                layout.parse_layout(json.dumps(value))

    def test_previous_v7_adds_memo_controls_to_edited_list(self):
        old = json.loads(layout.LAYOUT.read_bytes())
        old["tool_scenes"].pop("memo")
        old["tool_ui"]["memo_face"].pop("confirm_gap")
        old["tool_ui"]["memo_face"].pop("confirm_inset")
        old["tool_ui"].update(memo_top=124, memo_height=144, memo_width=181)
        memo = layout.tool_scenes.compile_scenes(layout.parse_layout(json.dumps(old)))["memo"]
        self.assertEqual(memo["list"]["rect"], [90, 124, 181, 144])
        self.assertEqual(memo["cancel"]["rect"], [101, 220, 74, 48])
        self.assertEqual(memo["remove"]["rect"], [185, 220, 74, 48])

    def test_background_registry_has_bounded_psram_startup_and_on_demand_modes(self):
        value = layout.load_layout()
        self.assertEqual(len(value["backgrounds"]["resources"]), 5)
        self.assertIn('#define DESKBOT_BACKGROUND_PRELOAD 1', layout.header_text(value))
        value["backgrounds"].update(policy="on_demand", max_bytes=259200)
        header = layout.header_text(layout.parse_layout(json.dumps(value)))
        self.assertIn('#define DESKBOT_BACKGROUND_PRELOAD 0', header)
        self.assertIn('#define DESKBOT_BACKGROUND_CACHE_BYTES 259200', header)
        source = (BOARD / "customer_ui/tool_face.cc").read_text("utf-8")
        self.assertIn('cached_bytes + bytes > DESKBOT_BACKGROUND_CACHE_BYTES', source)
        self.assertIn('MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT', source)
        self.assertIn('static_cast<unsigned>(BackgroundKind::Count)', source)

    def test_legacy_layout_keeps_existing_edits_and_adds_current_pomodoro(self):
        baseline = layout.load_layout()
        previous = {name: baseline[name] for name in ("screen", "swipe", "home", "muyu")}
        previous["schema"] = layout.LEGACY_SCHEMA
        previous["muyu"]["image_offset_y"] = 42
        converted = layout.parse_layout(json.dumps(previous))
        self.assertEqual(converted["muyu"]["image_offset_y"], 42)
        self.assertEqual(converted["pomodoro"], baseline["pomodoro"])
        self.assertEqual(converted["scenes"], baseline["scenes"])

    def test_v2_keeps_edited_timer_and_scene_names(self):
        old = layout.load_layout()
        old.pop("tool_scenes")
        old.pop("sample_pages")
        old.pop("backgrounds")
        old["schema"] = layout.LEGACY_TIMER_SCHEMA
        for key in ("sleep", "time_up", "home_overlays", "shared", "tool_ui"):
            old.pop(key)
        old["scenes"] = [scene for scene in old["scenes"] if scene["id"] not in ("MEMO", "SHELL")]
        old["scenes"][0].pop("overlays")
        for scene in old["scenes"]:
            if scene["id"] in ("SLEEP", "TIME_UP"):
                scene["layout"] = None
        old["scenes"][2]["label"] = "我的睡眠表盘"
        old["pomodoro"]["pause_resume"]["offset_x"] = 20
        converted = layout.parse_layout(json.dumps(old))
        self.assertEqual(converted["pomodoro"]["pause_resume"]["offset_x"], 20)
        sleep = next(scene for scene in converted["scenes"] if scene["id"] == "SLEEP")
        self.assertEqual(sleep["label"], "我的睡眠表盘")
        self.assertEqual(sleep["layout"], "sleep")
        self.assertEqual(converted["scenes"][0]["overlays"], "home_overlays")

    def test_v3_keeps_sleep_edits_and_adds_memo(self):
        old = layout.load_layout()
        old.pop("tool_scenes")
        old.pop("sample_pages")
        old.pop("backgrounds")
        old["schema"] = layout.LEGACY_OVERLAY_SCHEMA
        old.pop("shared")
        old.pop("tool_ui")
        old["scenes"] = [scene for scene in old["scenes"] if scene["id"] not in ("MEMO", "SHELL")]
        old["sleep"]["center_toggle"]["offset_x"] = 21
        converted = layout.parse_layout(json.dumps(old))
        self.assertEqual(converted["sleep"]["center_toggle"]["offset_x"], 21)
        self.assertEqual(converted["scenes"][2]["id"], "MEMO")

    def test_v4_memo_keeps_edited_paper_and_button_positions(self):
        old = layout.load_layout()
        old.pop("tool_scenes")
        old.pop("sample_pages")
        old.pop("backgrounds")
        old["schema"] = layout.LEGACY_MEMO_SCHEMA
        old.pop("shared")
        old.pop("tool_ui")
        old["scenes"] = [scene for scene in old["scenes"] if scene["id"] != "SHELL"]
        old["scenes"][2]["layout"] = "memo"
        old["memo"] = {
            "background_color": "#101b18", "text_color": "#edf6f1", "muted_color": "#a9c2b5",
            "button_color": "#24463c", "delete_color": "#693c33", "font": "font_puhui_14_1",
            "font_px": 14, "line_height": 18,
            "title": dict(width=160, height=25, offset_x=0, offset_y=-125, label="备忘录"),
            "counter": dict(width=126, height=25, offset_x=0, offset_y=-95),
            "note": dict(width=220, height=102, offset_x=0, offset_y=-17, radius=16, padding=10,
                         line_space=4, color="#1c3029"),
            "status": dict(width=240, height=25, offset_x=0, offset_y=54),
            "previous": dict(width=102, height=38, offset_x=-58, offset_y=88, radius=14,
                             label="上条", on_click="Previous"),
            "next": dict(width=102, height=38, offset_x=58, offset_y=88, radius=14,
                         label="下条", on_click="Next"),
            "delete": dict(width=92, height=36, offset_x=10, offset_y=130, radius=13,
                           label="删除", on_click="ConfirmDelete"),
            "labels": {**dict.fromkeys(layout.display_scene.MESSAGES, "提示"), "empty": "让小智帮你记一条", "loading": "正在读取",
                       "cancel": "取消", "confirm": "确认删除"},
        }
        converted = layout.parse_layout(json.dumps(old))
        objects = {item["name"]: item for item in converted["memo"]["objects"]}
        self.assertEqual(objects["delete"]["rect"], [144, 292, 92, 36])
        self.assertEqual(objects["paper"]["rect"], [70, 112, 220, 102])
        self.assertEqual(objects["note"]["rect"], [10, 10, 200, 82])
        self.assertEqual(layout.memo_scene(converted)["objects"][0]["style"]["font"], "font_puhui_14_1")

    def test_home_overlays_resolve_to_the_paired_resource_and_firmware_entries(self):
        bindings = layout.load_layout()["home_overlays"]
        objects, icons, members = read_home_resources(bindings)
        for group in ("listening", "caption", "status_bar", "notification", "wifi_setup"):
            entry = bindings[group]
            source = (BODY / "main" / entry["source"]).read_text(encoding="utf-8")
            body = source[source.index(entry["entry"]):].split("\n}", 1)[0]
            if group == "wifi_setup":
                self.assertIn("application.Alert(", body)
                self.assertEqual(entry["event"], bindings["caption"]["event"])
            else:
                self.assertIn(entry["event"], body)
        self.assertEqual(objects[bindings["listening"]["object"]]["type"], "anim")
        self.assertIn(bindings["listening"]["asset"], icons)
        self.assertIn(bindings["caption"]["font_asset"], members)
        bindings["caption"]["object"] = "missing_caption"
        with self.assertRaisesRegex(ValueError, "missing_caption"):
            read_home_resources(bindings)

    def test_invalid_schema_values_duplicates_and_bounds_are_rejected(self):
        baseline = json.loads(layout.LAYOUT.read_bytes())
        cases = []
        for changes in (
            lambda data: data.update(extra=1),
            lambda data: data["home"].update(chat_offset_x=131),
            lambda data: data["swipe"].update(min_distance=True),
            lambda data: data["screen"].update(width=320),
            lambda data: data["muyu"].update(strike_scale=256),
            lambda data: data.pop("pomodoro"),
            lambda data: data["pomodoro"]["pause_resume"].update(offset_y=179),
            lambda data: data["pomodoro"]["pause_resume"].update(on_click="start_knob_event_handler"),
            lambda data: data["pomodoro"]["progress"].update(stroke=171),
            lambda data: data["pomodoro"]["track"].update(color="#white"),
            lambda data: data["pomodoro"]["time_label"].update(top=291),
            lambda data: data["sleep"]["center_toggle"].update(offset_x=-121),
            lambda data: data["sleep"]["time_labels"].update(hour_width=300),
            lambda data: data["sleep"]["range"].update(rotation=360),
            lambda data: data["time_up"]["stop_slider"].update(container_width=199),
            lambda data: data["time_up"]["stop_slider"].update(touch_padding=-1),
            lambda data: data["time_up"]["snooze"].update(label=""),
            lambda data: data["tool_ui"].update(memo_top=124, memo_width=236),
            lambda data: data["tool_ui"].update(row_height=47),
            lambda data: data["shared"]["components"]["pill_button"]["style"].update(pressed_opacity=256),
            lambda data: data["shared"]["colors"].update(surface="#bad"),
            lambda data: data["tool_ui"].update(surface={"color_token": "unknown"}),
            lambda data: data["pomodoro"].update(background_color={"color_token": "surface", "extra": 0}),
            lambda data: data["home_overlays"].update(resource_image="../assets-8m.bin"),
            lambda data: data["scenes"][0].update(overlays="missing"),
            lambda data: data["scenes"].append(data["scenes"][0]),
            lambda data: data["scenes"][-1].update(in_swipe_cycle=True),
        ):
            changed = json.loads(json.dumps(baseline))
            changes(changed)
            cases.append(changed)
        cases.append(b'{"schema":"first","schema":"second"}')
        reordered = json.loads(json.dumps(baseline))
        reordered["scenes"][1], reordered["scenes"][2] = reordered["scenes"][2], reordered["scenes"][1]
        cases.append(reordered)
        with tempfile.TemporaryDirectory(prefix="display-layout-") as folder:
            path = Path(folder) / "layout.json"
            for value in cases:
                raw = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
                path.write_bytes(raw)
                with self.subTest(value=raw[:60]), self.assertRaises(ValueError):
                    layout.load_layout(path)

    def test_generator_accepts_cmake_binary_output_path(self):
        script = Path(layout.__file__)
        with tempfile.TemporaryDirectory(prefix="display-layout-output-") as folder:
            output = Path(folder) / layout.HEADER
            result = subprocess.run(
                [sys.executable, str(script), "--layout", str(layout.LAYOUT), "--output", str(output)],
                cwd=ROOT, capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_text(encoding="ascii"), layout.header_text(layout.load_layout()))

    def test_firmware_consumers_use_generated_values(self):
        bridge = (BOARD / "ui_bridge.cc").read_text(encoding="utf-8")
        interface = (BOARD / "ui_bridge.h").read_text(encoding="utf-8")
        muyu = (BOARD / "customer_ui/alarm_muyu.cc").read_text(encoding="utf-8")
        cmake = (BODY / "main/CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("DESKBOT_DISPLAY_HOME_CHAT_WIDTH", bridge)
        self.assertIn("DESKBOT_DISPLAY_SWIPE_EDGE_DEPTH", interface)
        self.assertIn("static_assert(DISPLAY_WIDTH == DESKBOT_DISPLAY_SCREEN_WIDTH", interface)
        for field in ("TAP_SLOP", "STRIKE_MS", "SAVE_MS"):
            self.assertIn("DESKBOT_TOOL_WOODFISH_" + field, muyu)
        shell = (BOARD / "customer_ui/shell_page.cc").read_text(encoding="utf-8")
        for field in ("REFRESH_MS",):
            self.assertIn("DESKBOT_TOOL_SHELL_FACE_" + field, shell)
        ui = BOARD / "customer_ui"
        face = (ui / "clock_face.cc").read_text("utf-8")
        tool_face = (ui / "tool_face.cc").read_text("utf-8")
        self.assertIn("deskbot_tool_face::Button(page, spec", face)
        self.assertIn("spec.pressed_opacity", tool_face)
        for field in ("RING_INNER", "RING_OUTER", "TOUCH_SIZE"):
            self.assertIn("DESKBOT_TOOL_CLOCK_" + field, face)
        for filename in ("alarm_pomodoro.cc", "alarm_sleep_24h.cc", "alarm_end.cc"):
            source = (ui / filename).read_text("utf-8")
            self.assertIn("face::Time(page)", source)
            self.assertIn("face::Button(page", source)
            self.assertIn("scene::k", source)
        self.assertIn("scene::kWoodfishStrike", muyu)
        self.assertIn("DESKBOT_BIND_WOODFISH_STRIKE", muyu)
        self.assertIn("scene::kShellLiveProgress", shell)
        self.assertIn("DESKBOT_BIND_SHELL_LIVE_ARCHIVE", shell)
        self.assertIn("scene::kClockLeft", face)
        self.assertIn("add_custom_command(", cmake)
        self.assertIn("${PYTHON}", cmake)
        self.assertIn('DEPENDS "${DISPLAY_MENU_LAYOUT}" "${DISPLAY_MENU_GENERATOR}"', cmake)
        self.assertIn('${PROJECT_DIR}/scripts/display_scene.py', cmake)


if __name__ == "__main__":
    unittest.main()
