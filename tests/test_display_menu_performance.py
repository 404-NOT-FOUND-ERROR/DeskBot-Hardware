import json
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts.display_menu_observation import BASE_STEPS, TOOL_STEPS, FIRST_OPEN
from scripts.display_menu_performance import (
    compare_performance,
    summarize_performance,
    write_performance_comparison,
    write_performance_summary,
)


IDENTITY = {
    "port": "COM4",
    "device_id": "device-test",
    "boot_id": "boot-test",
    "app_elf_sha256": "a" * 64,
}


class DisplayMenuPerformanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.run = Path(self.temp.name)
        self.display_dir = self.run / "display-regression"
        self.display_dir.mkdir()
        self.display_report = self.display_dir / "report.json"
        self.write_display_report()

    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_display_report(self, *, result="passed"):
        steps = []
        for name, _, _ in BASE_STEPS:
            path = self.display_dir / name / "report.json"
            self.write_json(path, {
                "schema": "deskbot.display_menu_observation/v1",
                "result": "observed",
                **IDENTITY,
                "samples": [{"memory": {
                    "internal_free": 30_000,
                    "internal_min": 18_000,
                    "dma_largest": 8_000,
                    "psram_free": 12_000_000,
                }}],
                "display_errors": 0,
                "uncompleted_tiles": 0,
                "face_pipeline": [],
                "face_frames": [],
                "reply_audio": [],
            })
            steps.append({
                "step": name,
                "result": "observed",
                "boot_id": IDENTITY["boot_id"],
                "samples": 1,
                "display_errors": 0,
                "uncompleted_tiles": 0,
                "report": f"{name}/report.json",
            })
        self.write_json(self.display_report, {
            "schema": "deskbot.display_menu_install_check/v1",
            "result": result,
            "suite": "basic",
            "plan_id": "plan-test",
            **IDENTITY,
            "steps": steps,
        })

    def add_measurements(self, root, *, boot_id, app_elf, ready_delay, frame_delay, first_write):
        report_path = root / "report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report["boot_id"] = boot_id
        report["app_elf_sha256"] = app_elf
        for step in report["steps"]:
            step["boot_id"] = boot_id
            observation_path = root / step["report"]
            observation = json.loads(observation_path.read_text(encoding="utf-8"))
            observation["boot_id"] = boot_id
            observation["app_elf_sha256"] = app_elf
            if step["step"] == "menu-open":
                observation["touch"] = {
                    "action": "menu-open",
                    "initial_application": "idle",
                    "presentation": {
                        "state": "completed",
                        "origin": "touch_release",
                        "ready_delay_us": 1000,
                        "first_delay_us": ready_delay,
                        "frame_delay_us": frame_delay,
                        "pixels": 360 * 360,
                        "blocks": 1,
                    },
                }
            if step["step"] == "start-listening":
                observation["reply_audio"] = [{
                    "log_ms": 100,
                    "first_write_ms": first_write,
                    "decode_errors": 0,
                }]
            self.write_json(observation_path, observation)
        self.write_json(report_path, report)

    def test_comparison_reports_page_memory_display_and_audio_deltas(self):
        self.add_measurements(self.display_dir, boot_id="boot-baseline",
                              app_elf="a" * 64, ready_delay=100_000,
                              frame_delay=120_000, first_write=40)
        candidate_dir = self.run / "candidate" / "display-regression"
        shutil.copytree(self.display_dir, candidate_dir)
        candidate_report = candidate_dir / "report.json"
        candidate = json.loads(candidate_report.read_text(encoding="utf-8"))
        candidate["plan_id"] = "candidate-plan"
        self.write_json(candidate_report, candidate)
        self.add_measurements(candidate_dir, boot_id="boot-candidate",
                              app_elf="b" * 64, ready_delay=150_000,
                              frame_delay=180_000, first_write=60)

        result, inputs = compare_performance(self.display_report, candidate_report)

        self.assertEqual(result["schema"], "deskbot.display_menu_performance_comparison/v1")
        self.assertEqual(result["memory_floor"]["internal_min"]["delta"], 0)
        self.assertEqual(result["display"]["display_errors"]["delta"], 0)
        menu = next(row for row in result["page_presentations"] if row["action"] == "menu-open")
        self.assertEqual(menu["timings_us"]["first_delay_us"]["p95_delta"], 50_000)
        self.assertEqual(result["reply_audio"]["samples"], {"baseline": 1, "candidate": 1})
        self.assertEqual(result["reply_audio"]["metrics"]["first_write_ms"]["p95_delta"], 20)
        self.assertIn(self.display_report.resolve(), inputs)
        self.assertIn(candidate_report.resolve(), inputs)

        output = write_performance_comparison(self.display_report, candidate_report, None)
        self.assertTrue(output.is_file())

    def test_comparison_rejects_the_same_firmware_boot(self):
        candidate_dir = self.run / "candidate" / "display-regression"
        shutil.copytree(self.display_dir, candidate_dir)
        candidate_report = candidate_dir / "report.json"
        candidate = json.loads(candidate_report.read_text(encoding="utf-8"))
        candidate["plan_id"] = "candidate-plan"
        self.write_json(candidate_report, candidate)
        for step in candidate["steps"]:
            observation_path = candidate_dir / step["report"]
            observation = json.loads(observation_path.read_text(encoding="utf-8"))
            self.write_json(observation_path, observation)

        with self.assertRaisesRegex(ValueError, "independent firmware boots"):
            compare_performance(self.display_report, candidate_report)

    def test_summary_binds_boot_and_collects_display_audio_and_memory(self):
        listening = self.display_dir / "start-listening" / "report.json"
        report = json.loads(listening.read_text(encoding="utf-8"))
        report["face_pipeline"] = [
            {"mode": "listening", "metrics": {
                "active_lcd_interval": {"count": 10, "p95_us": 60_000, "max_us": 81_000},
            }},
            {"mode": "listening", "metrics": {
                "active_lcd_interval": {"count": 12, "p95_us": 70_000, "max_us": 82_000},
            }},
        ]
        report["face_frames"] = [{"cadence_us": 82_000, "frame_id": 12, "mode": "listening"}]
        report["reply_audio"] = [{"log_ms": 900, "written": 24, "decode_errors": 0}]
        self.write_json(listening, report)

        result, _ = summarize_performance(self.display_report)

        self.assertEqual(result["boot_id"], IDENTITY["boot_id"])
        self.assertEqual(result["memory_floor"]["internal_min"], 18_000)
        self.assertEqual(result["face_modes"]["listening"]["active_lcd_interval"], {
            "windows": 2, "samples": 22, "max_window_p95_us": 70_000, "max_us": 82_000,
            "source": listening.resolve().as_posix(),
        })
        self.assertEqual(result["logged_long_frames"][0]["frame_id"], 12)
        self.assertEqual(result["reply_audio"][0]["written"], 24)
        self.assertEqual(result["observations"][0]["report"].split("/")[-2:], [
            "menu-open", "report.json",
        ])

    def test_rejects_observation_from_another_boot(self):
        path = self.display_dir / "menu-open" / "report.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["boot_id"] = "boot-other"
        self.write_json(path, report)

        with self.assertRaisesRegex(ValueError, "another firmware, device, port or boot"):
            summarize_performance(self.display_report)

    def test_rejects_incomplete_or_failed_display_runs(self):
        self.write_display_report(result="in_progress")

        with self.assertRaisesRegex(ValueError, "complete passing display regression"):
            summarize_performance(self.display_report)

    def test_rejects_observation_that_disagrees_with_step_receipt(self):
        path = self.display_dir / "menu-open" / "report.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["display_errors"] = 1
        self.write_json(path, report)

        with self.assertRaisesRegex(ValueError, "disagrees with the regression step"):
            summarize_performance(self.display_report)

    def test_summary_never_overwrites_a_measurement_report(self):
        with self.assertRaisesRegex(ValueError, "overwrite an input report"):
            write_performance_summary(self.display_report, (), self.display_report)


    def tools(self, name):
        root = self.run / name
        identity = dict(IDENTITY, boot_id="boot-" + name)
        steps = []
        for step, action, app in TOOL_STEPS:
            file = f"{step}/report.json"
            obs = json.loads((self.display_dir / "menu-open/report.json").read_bytes())
            obs["samples"][0]["memory"]["psram_free"] = 13_500_000
            obs.update(identity, touch={"action": action, "initial_application": app or "speaking",
                "presentation": {"origin": "reminder_due" if action == "timer-test" else "touch_release",
                                 "state": "completed", "first_delay_us": 50000, "frame_delay_us": 110000}})
            self.write_json(root / file, obs)
            steps.append(dict(step=step, report=file, boot_id=identity["boot_id"], result="observed",
                              visit="created" if step in FIRST_OPEN else None, samples=1,
                              display_errors=0, uncompleted_tiles=0))
        report = root / "report.json"
        self.write_json(report, dict(identity, schema="deskbot.display_menu_install_check/v1",
                                     suite="tools", result="passed", plan_id=name, steps=steps))
        voice = root / "voice.json"
        obs["samples"][0]["application"] = {"value": "speaking"}
        obs["samples"][0]["memory"]["internal_min"] = 15000
        obs["face_pipeline"] = [
            {"mode": mode, "metrics": {"active_lcd_interval": {"count": 7, "p95_us": 80000, "max_us": 83000}}}
            for mode in ("idle", "listening", "speaking")]
        obs["reply_audio"] = [dict(log_ms=t, first_write_ms=1000, max_receive_gap_ms=100,
                                   max_write_gap_ms=15, missing_frames=0, concealed_frames=0,
                                   decode_errors=0, rejected=0, written=10, empty_pcm_with_input=0)
                              for t in (100, 200, 300)]
        self.write_json(voice, obs)
        return report, voice

    def pair(self):
        a, av = self.tools("before")
        b, bv = self.tools("after")
        return dict(baseline_report=a, candidate_report=b, baseline_observations=[av],
                    candidate_observations=[bv], budget=True)

    def test_budget_isolates_fixed_route_and_rejects_missing_voice(self):
        args = self.pair()
        report, _ = compare_performance(**args)
        self.assertEqual(report["budget"]["status"], "passed")
        checks = {row["metric"]: row for row in report["budget"]["checks"]}
        self.assertEqual(checks["internal_min"]["candidate"], 18000)
        self.assertEqual(checks["speaking.internal_min"]["candidate"], 15000)
        args["candidate_observations"] = []
        output = self.run / "budget.json"
        with self.assertRaisesRegex(ValueError, "needs attention"):
            write_performance_comparison(**args, output=output, require_budget=True)
        self.assertEqual(json.loads(output.read_bytes())["budget"]["status"], "pending")

    def test_budget_keeps_single_bad_frame_and_never_overwrites_sources(self):
        args = self.pair()
        voice = args["candidate_observations"][0]
        data = json.loads(voice.read_bytes())
        data["reply_audio"] *= 10
        data["reply_audio"][0]["decode_errors"] = 1
        self.write_json(voice, data)
        report, _ = compare_performance(**args)
        decision = report["budget"]
        self.assertEqual(decision["status"], "failed")
        self.assertEqual(decision["first_issue"]["metric"], "decode_errors")
        self.assertEqual(decision["first_issue"]["source"], voice.resolve().as_posix())
        with self.assertRaisesRegex(ValueError, "overwrite"):
            write_performance_comparison(**args, output=voice)

    def test_budget_handles_boundary_sample_gaps_and_context_drift(self):
        args = self.pair()
        path = args["candidate_report"].parent / "listening-menu-back/report.json"
        obs = json.loads(path.read_bytes())
        obs["touch"]["initial_application"] = "listening"
        obs["samples"][0]["memory"]["dma_largest"] = 4096
        del obs["samples"][0]["memory"]["psram_free"]
        self.write_json(path, obs)
        decision = compare_performance(**args)[0]["budget"]
        checks = {row["metric"]: row for row in decision["checks"]}
        self.assertEqual(checks["dma_largest"]["status"], "warning")
        self.assertEqual(checks["psram_free"]["status"], "pending")
        self.assertEqual(checks["listening-menu-back.first_delay_us"]["status"], "pending")
        obs["samples"][0]["memory"]["dma_largest"] -= 1
        self.write_json(path, obs)
        self.assertEqual(compare_performance(**args)[0]["budget"]["status"], "failed")

    def test_retest_prioritizes_errors_and_distinguishes_missing_baseline(self):
        args = self.pair()
        args["baseline_observations"] = []
        path = args["candidate_report"].parent / "memo-open/report.json"
        raw = json.loads(path.read_bytes())
        raw["touch"]["presentation"].update(first_delay_us=130000, frame_delay_us=170000)
        self.write_json(path, raw)
        report, _ = compare_performance(**args)
        first, missing = report["retest"]["actions"]
        self.assertEqual((first["id"], first["status"]), ("memo-open", "failed"))
        self.assertEqual([m["status"] for m in first["metrics"]], ["failed", "warning"])
        self.assertEqual((missing["id"], missing["method"]), ("baseline", None))
        self.assertTrue(all(m["baseline_delta"] is None for m in missing["metrics"]))

    def test_budget_requires_own_boot_and_matching_device(self):
        args = self.pair()
        args["candidate_observations"] = args["baseline_observations"]
        with self.assertRaisesRegex(ValueError, "another firmware"):
            compare_performance(**args)
        args["candidate_observations"] = []
        for path in args["candidate_report"].parent.rglob("report.json"):
            self.write_json(path, dict(json.loads(path.read_bytes()), device_id="different"))
        with self.assertRaisesRegex(ValueError, "same device"):
            compare_performance(**args)


if __name__ == "__main__":
    unittest.main()
