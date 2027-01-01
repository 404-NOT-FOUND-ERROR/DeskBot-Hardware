"""Regression checks for the module registry and low-noise build entry."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import build_log
from protocol.frame_timing_patch import patch_frame_deadline, patch_lcd_bridge


ROOT = build_log.ROOT
BINARY = ROOT / "scripts/idf-build.py"
spec = importlib.util.spec_from_file_location("deskbot_idf_build", BINARY)
build = importlib.util.module_from_spec(spec)
# Resolve the script's sibling imports without rolling back newly loaded protocol classes.
with patch.object(sys, "path", [str(BINARY.parent), *sys.path]):
    spec.loader.exec_module(build)


class FrameDeadlinePatchTests(unittest.TestCase):
    def test_overdue_render_yields_once_before_waiting_for_the_next_tick(self):
        source = """    uint32_t timer_delay = 1; // Default delay
            timer_delay = gfx_timer_handler(&ctx->timer.timer_mgr);
                if (gfx_render_handler(ctx)) {
            deskbot_gfx_wait(pdMS_TO_TICKS(task_delay), false);
"""

        patched = patch_frame_deadline(source.encode("utf-8")).decode("utf-8")

        self.assertIn("bool retried_overdue = false;", patched)
        self.assertIn("const int64_t remaining_us", patched)
        self.assertEqual(patched.count("deskbot_gfx_wait(0, true);"), 1)
        self.assertIn("deskbot_gfx_wait(ticks ? ticks : 1, false);", patched)
        self.assertIn("if (!rendered || timer_delay == ANIM_NO_TIMER_READY)", patched)

    def test_lcd_trace_marks_the_wait_between_submit_and_completion(self):
        source = '''#include "esp_log.h"
esp_err_t dummy_draw_blit(void) {
    esp_err_t ret = display_lcd_blit_area(impl->panel, x_start, y_start, x_end, y_end, frame_buffer);
    if (ret != ESP_OK) {
        ESP_LOGE(TAG, "Blit area failed: %s", esp_err_to_name(ret));
    }
    uint32_t pending = wait_mask;
    while (pending) {
        uint32_t events = 0;
        (void)xTaskNotifyWait(0, wait_mask, &events, portMAX_DELAY);
    }
    impl->dummy_draw_wait_task = NULL;
    impl->dummy_draw_wait_mask = 0;
    return ESP_OK;
}'''

        patched = patch_lcd_bridge(source.encode("utf-8")).decode("utf-8")

        self.assertIn('#include "widget/deskbot_frame_timing.h"', patched)
        submit = patched.index("deskbot_frame_trace_mark(TraceLcd, TraceSubmit);")
        blit = patched.index("display_lcd_blit_area(")
        waiting = patched.index("deskbot_frame_trace_mark(TraceLcd, TraceWait);")
        completed = patched.index("deskbot_frame_timing_lcd((uint32_t)(wait_start - submit_start)")
        self.assertLess(submit, blit)
        self.assertLess(blit, waiting)
        self.assertLess(waiting, completed)
        self.assertEqual(patched.count("deskbot_frame_trace_mark(TraceLcd, TraceDrain);"), 2)


class DiagnosticTests(unittest.TestCase):
    def test_n32r16_lcd_uses_staged_dma_for_psram_color_frames(self):
        source = (ROOT / "firmware/body/main/boards/esp_vocat/esp_vocat.cc").read_text(encoding="utf-8")
        self.assertIn("io_config.flags.psram_dma_direct = false;", source)

    def test_first_actionable_error_survives_wrapper_and_secondary_failures(self):
        diagnostic = build_log.diagnose([
            "OSError: optional debugger symbols unavailable",
            "FAILED: device.cc.obj " + "x" * 800,
            "D:/workspace/device.cc:30:2: fatal error: panel.h: No such file",
            "D:/workspace/other.cc:3:9: error: unknown identifier",
            "ninja: build stopped: subcommand failed.",
        ])
        self.assertEqual((diagnostic["category"], diagnostic["line"]), ("compiler", 3))
        self.assertTrue(all(len(line) <= 260 for line in diagnostic["lines"]))

    def test_partition_and_linker_errors(self):
        for text, category in [
            ("Error: app partition is too small for binary xiaozhi.bin size 0x600000:", "partition"),
            ("Error: All app partitions are too small for binary xiaozhi.bin size 0x610000:", "partition"),
            ("Error: data (spiffs) partition is too small for binary assets.bin size 0x801000:", "partition"),
            ("device.obj: undefined reference to lcd_init", "linker"),
            ("CMake Error at main/CMakeLists.txt:50 (message):", "cmake"),
            ("ninja: error: 'resources.bin', needed by 'xiaozhi.elf', missing", "ninja"),
        ]:
            with self.subTest(category=category):
                self.assertEqual(build_log.diagnose([text])["category"], category)

    def test_idf_requirement_precedes_powershell_wrapper(self):
        diagnostic = build_log.diagnose([
            "Exception: scripts/preflight-deskbot-toolchain.ps1:41",
            "   | Command failed (1): python.exe idf.py --version",
            "   | The following Python requirements are not satisfied:",
            "   | Requirement 'esptool~=4.14' was not met. Installed version: 4.12.0",
            "Preflight error: failed to start build",
        ])
        self.assertEqual(diagnostic["category"], "dependency")
        self.assertEqual(diagnostic["line"], 3)
        self.assertIn("esptool~=4.14", "\n".join(diagnostic["lines"]))

    def test_partition_warning_does_not_hide_the_compile_error(self):
        diagnostic = build_log.diagnose([
            "Warning: 1/2 app partitions are too small for binary xiaozhi.bin size 0x610000:",
            "D:/workspace/display.cc:12:2: error: panel was not declared",
        ])
        self.assertEqual((diagnostic["category"], diagnostic["line"]), ("compiler", 2))

    def test_archived_artifact_is_independent_of_incremental_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            output = root / "build"
            output.mkdir()
            artifact = output / "xiaozhi.bin"
            artifact.write_bytes(b"old firmware")
            record = build.archive_outputs(output, [artifact], root / "run")[artifact.name]
            archived = Path(record["path"])
            artifact.write_bytes(b"new firmware")
            self.assertEqual(archived.read_bytes(), b"old firmware")
            self.assertEqual(record["sha256"], build.digest(archived))

    def test_keyword_expansion_preserves_original_log_and_bounds_output(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "archived.log"
            raw = "\x1b[31msetup\x1b[0m\r\r\n" + "\r\n".join(f"match token {i}" for i in range(20))
            log.write_bytes(raw.encode("utf-8"))
            result = subprocess.run([sys.executable, str(BINARY), "analyze", "--log", str(log),
                                     "--grep", "MATCH TOKEN", "--context", "0"],
                                    text=True, encoding="utf-8", capture_output=True, check=True)
            self.assertEqual(result.stdout.count("match token"), 3)
            self.assertNotIn("\x1b", result.stdout)
            self.assertIn(">     2 | match token 0", result.stdout)
            self.assertEqual(log.read_bytes(), raw.encode("utf-8"))

    def test_registry_resolves_current_module(self):
        result = subprocess.run([sys.executable, str(ROOT / "scripts/dev-module.py"), "display-menu"],
                                text=True, encoding="utf-8", capture_output=True, check=True)
        data = json.loads(result.stdout)
        self.assertEqual(data["build_profile"], build.PROFILE)
        self.assertTrue(all((ROOT / file).is_file() for file in data["sources"].values()))
        self.assertIn("tests/test_studio_display_query.py", data["check"])

    def test_registry_resolves_realtime_face_and_xiaozhi_voice(self):
        for module_id, source, check in [
            ("realtime-face", "assets/procedural-face/motion.json", "tests/test_procedural_face.py"),
            ("xiaozhi-voice", "firmware/body/main/application.cc", "tests/test_daily_interaction.py"),
        ]:
            with self.subTest(module=module_id):
                result = subprocess.run(
                    [sys.executable, str(ROOT / "scripts/dev-module.py"), module_id],
                    text=True, encoding="utf-8", capture_output=True, check=True,
                )
                module = json.loads(result.stdout)
                self.assertEqual(module["build_profile"], build.PROFILE)
                self.assertIn(source, module["sources"].values())
                self.assertIn(check, [entry.partition("::")[0] for entry in module["check"]])

    def test_procedural_face_build_generates_a_hashed_motion_summary(self):
        header_path = ROOT / "firmware/body" / build.FACE_HEADER
        tracked = header_path.read_bytes()
        (ROOT / "tmp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as folder:
            header, summary = build.generate_procedural_face_motion(Path(folder), io.BytesIO())
            self.assertTrue((ROOT / summary["summary_path"]).is_file())

        self.assertEqual(summary["schema"], "deskbot.procedural_face_generation/v1")
        self.assertEqual(summary["motion_schema"], "deskbot.procedural_motion/v3")
        self.assertEqual(summary["character"], json.loads(build.FACE_MOTION.read_bytes())["character"])
        self.assertEqual(summary["renderer"]["path"], build.FACE_RASTER)
        self.assertEqual(summary["renderer"]["sha256"], build.digest(ROOT / "firmware/body" / build.FACE_RASTER))
        self.assertEqual(summary["speech_adapter"]["path"], build.FACE_VOICE_ADAPTER)
        self.assertEqual(header, tracked.replace(b"\r\n", b"\n"))
        self.assertEqual(header_path.read_bytes(), tracked)

    def test_wifi_build_stages_the_paired_profile_and_keeps_native_error(self):
        sources = [
            ("expression", "wifi_expression.local.h"),
            ("touch", "head_touch_wifi.local.h"),
        ]
        (ROOT / "tmp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "tmp") as folder:
            run = Path(folder)
            source = run / "source"
            for channel, header in sources:
                profile = source / channel
                profile.mkdir(parents=True)
                (profile / "receiver.json").write_text(json.dumps({
                    "firmware_sha256": "installed", "graph_sha256": "previous", "role_id": "airboat-face-v1",
                    "token_file": "token.txt", "cert_file": "server.pem", "key_file": "server-key.pem",
                }), encoding="utf-8")
                (profile / "token.txt").write_text(channel, encoding="ascii")
                (profile / "server.pem").write_text("fixture", encoding="ascii")
                (profile / "server-key.pem").write_text("fixture", encoding="ascii")
                (profile / header).write_text("fixture", encoding="ascii")

            def run_builder(report, _env, _lock, log, directory):
                self.assertTrue(report["display_lab"])
                self.assertEqual(directory, run)
                log.write(b"D:/test/display.c:7:2: error: first failure\n")
                raise build.StepFailed(37)

            target = {"release_target": {"assets": {"bytes": 8388608}}, "toolchain": {"idf_python": {"path": sys.executable}}}
            with (patch.object(build, "new_run", return_value=run),
                  patch.object(build, "preflight", return_value=(target, {}, {})),
                  patch.object(build, "build", side_effect=run_builder),
                  contextlib.redirect_stdout(io.StringIO())):
                status = build.execute("build", build.PROFILE, wifi_profile=source, display_lab=True)
            self.assertEqual(status, 37)
            report = json.loads((run / "report.json").read_bytes())
            self.assertEqual(report["diagnostic"]["category"], "compiler")
            self.assertNotIn("artifacts", report)
            copy = json.loads((run / "wifi/expression/receiver.json").read_bytes())
            packaged = json.loads((build.R8 / "report.json").read_bytes())
            self.assertIsNone(copy["firmware_sha256"])
            self.assertEqual(copy["graph_sha256"], packaged["graph_sha256"])
            self.assertFalse((run / "wifi/expression/server-key.pem").exists())
            original = json.loads((source / "expression/receiver.json").read_bytes())
            self.assertEqual((original["firmware_sha256"], original["graph_sha256"]), ("installed", "previous"))


@unittest.skipUnless(os.name == "nt", "PowerShell firmware entry")
class BuildEntryTests(unittest.TestCase):
    def test_frame_deadline_flag_reaches_the_n32r16_patch_script(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            project = run / "project"
            project.mkdir()
            output = run / "output"
            report = {
                "profile": build.PROFILE,
                "toolchain": {"idf_python": {"path": sys.executable}},
                "display_lab": False,
                "frame_deadline": True,
            }

            with patch.object(build.subprocess, "run", return_value=unittest.mock.Mock(returncode=0)) as invoke:
                build.build_action("Configure", project, output, {"IDF_PATH": "D:/idf"}, report, io.BytesIO())

            command = invoke.call_args.args[0]
            self.assertIn("-FrameDeadline", command)
            build_script = (ROOT / "scripts/build-body.ps1").read_text(encoding="utf-8")
            self.assertIn("DESKBOT_FRAME_DEADLINE=$([bool]$FrameDeadline)", build_script)

    def test_procedural_face_flag_reaches_the_n32r16_build(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            project = run / "project"
            project.mkdir()
            output = run / "output"
            report = {
                "profile": build.PROFILE,
                "toolchain": {"idf_python": {"path": sys.executable}},
                "display_lab": False,
                "procedural_face": True,
            }

            with patch.object(build.subprocess, "run", return_value=unittest.mock.Mock(returncode=0)) as invoke:
                build.build_action("Configure", project, output, {"IDF_PATH": "D:/idf"}, report, io.BytesIO())

            command = invoke.call_args.args[0]
            self.assertIn("-ProceduralFace", command)
            build_script = (ROOT / "scripts/build-body.ps1").read_text(encoding="utf-8")
            self.assertIn("DESKBOT_PROCEDURAL_FACE=$([bool]$ProceduralFace)", build_script)

    def test_native_build_failure_reaches_runner_and_report(self):
        with tempfile.TemporaryDirectory() as folder:
            run = Path(folder)
            project, output = run / "project", run / "output"
            project.mkdir()
            (project / build.DEFAULTS).touch()
            idf = run / "tools"
            idf.mkdir()
            (idf / "idf.py").write_text(
                'print("D:/test/main.cc:3:1: fatal error: stopped"); raise SystemExit(37)\n',
                encoding="utf-8",
            )
            env = dict(os.environ, IDF_PATH=str(run))
            toolchain = {"toolchain": {"idf_python": {"path": sys.executable}}}

            def invoke(report, environment, lock, log, receipt_path):
                report["stage"] = "build"
                self.assertEqual(receipt_path, run)
                build.build_action("Build", project, output, environment, report, log)

            with (patch.object(build, "new_run", return_value=run),
                  patch.object(build, "preflight", return_value=(toolchain, env, {})),
                  patch.object(build, "build", side_effect=invoke),
                  contextlib.redirect_stdout(io.StringIO())):
                result = build.execute("build", build.PUBLIC_PROFILE)

            report = json.loads((run / "report.json").read_bytes())
            self.assertEqual((result, report["exit_code"]), (37, 37))
            self.assertEqual(report["diagnostic"]["category"], "compiler")
            self.assertIn("fatal error: stopped", (run / "raw.log").read_text(encoding="utf-8"))
            self.assertNotIn("artifacts", report)


if __name__ == "__main__":
    unittest.main()
