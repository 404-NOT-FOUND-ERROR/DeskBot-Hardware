import json
from pathlib import Path
import tempfile
import unittest

from scripts.display_menu_observation import BASE_STEPS
from scripts.display_menu_performance import summarize_performance, write_performance_summary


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


if __name__ == "__main__":
    unittest.main()
