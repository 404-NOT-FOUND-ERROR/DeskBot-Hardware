"""Regress time coverage, calibration isolation and offline CSI report delivery."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import csi_replay as subject


def sample(stamp, sequence=1, power=100):
    return {"seq": sequence, "t_ms": stamp, "rssi": -50, "format": 1, "agc": 30,
            "fft": -40, "first_word_invalid": 0, **{f"p{index}": power for index in range(8)}}


def capture(condition="quiet", *, active_power=200):
    rows = [sample(stamp, index + 1) for index, stamp in enumerate(range(0, 18000, 100))]
    if condition == "pass":
        for row in rows:
            if 6000 <= row["t_ms"] < 11000 and row["seq"] % 2:
                row["p0"] = active_power
    return {
        "schema": "deskbot.sensor_lab/v1", "mode": "csi", "status": "completed", "label": condition,
        "device_id": "device-test", "boot_id": "boot-test", "app_elf_sha256": "a" * 64,
        "expected_app_elf_sha256": "a" * 64,
        "receipt": {"target_id": "device-test", "boot_id": "boot-test", "state": "ready", "reason": "sensor_started"},
        "begin": {"duration_ms": 18000}, "end": {"samples": len(rows), "errors": 0, "dropped": 0, "reason": "completed"},
        "display": {"errors": 0, "uncompleted_tiles": 0}, "invalid_sensor_lines": 0, "connection_error": None,
        "samples": rows, "probe": [{"channel": 1}], "summary": {"effective_hz": 10},
        "transfer": {"numbered": True, "missing_sequences": []},
    }


def windows(scores):
    return [{"start_ms": index * 1000, "end_ms": (index + 1) * 1000,
             "ready": score is not None, "score": score} for index, score in enumerate(scores)]


class CSIReplayTests(unittest.TestCase):
    def setUp(self):
        self.config = deepcopy(subject.DEFAULT_CONFIG)

    def test_percentile_matches_inclusive_linear_interpolation(self):
        self.assertIsNone(subject.percentile([]))
        self.assertEqual(subject.percentile([5]), 5)
        self.assertEqual(subject.percentile([0, 10]), 9)

    def test_jitter_around_nominal_ticks_keeps_occupied_time_bins(self):
        rows = [sample(stamp + (3 if index % 2 else -3), index + 1)
                for index, stamp in enumerate(range(1000, 17000, 100))]
        result = subject.time_windows(rows, self.config)
        self.assertTrue(all(window["ready"] for window in result))
        self.assertTrue(all(window["occupied_bins"] == 10 for window in result))

    def test_bursts_and_gaps_remain_visible(self):
        rows = [sample(1000 + index, index + 1) for index in range(20)]
        result = subject.time_windows(rows, self.config)
        self.assertEqual(result[0]["occupied_bins"], 1)
        self.assertEqual(result[0]["adjacent_pairs"], 0)
        self.assertFalse(any(window["ready"] for window in result))
        self.assertTrue(all(window["score"] is None for window in result))

    def test_zero_power_and_radio_format_changes_do_not_create_pairs(self):
        rows = [sample(stamp, index + 1, power=0 if index == 0 else 100)
                for index, stamp in enumerate(range(1000, 2000, 100))]
        for row in rows:
            row["format"] = row["seq"] % 2
        result = subject.time_windows(rows, self.config)[0]
        self.assertEqual(result["occupied_bins"], 9)
        self.assertEqual(result["adjacent_pairs"], 0)
        self.assertFalse(result["ready"])

    def test_normalization_is_scale_invariant_and_keeps_gain_diagnostics(self):
        rows = [sample(stamp, index + 1) for index, stamp in enumerate(range(1000, 2000, 100))]
        scaled = deepcopy(rows)
        for row in scaled:
            row["agc"] += row["seq"] % 2
            for key in subject.CSI_POWER_FIELDS:
                row[key] *= row["seq"] % 2 + 1
        result = subject.time_windows(scaled, self.config)[0]
        self.assertAlmostEqual(result["score"], 0)
        self.assertEqual(result["gain_transitions"], 9)

    def test_capture_identity_sequences_and_display_errors_are_validated(self):
        report = capture()
        expected = {key: report[key] for key in ("device_id", "boot_id", "app_elf_sha256")}
        subject.validate_capture(report, expected)
        changed = deepcopy(report)
        changed["boot_id"] = "other-boot"
        with self.assertRaisesRegex(ValueError, "device_boot_or_firmware"):
            subject.validate_capture(changed, expected)
        changed = deepcopy(report)
        changed["display"]["errors"] = 1
        with self.assertRaisesRegex(ValueError, "capture_or_display_errors"):
            subject.validate_capture(changed, expected)
        changed = deepcopy(report)
        changed["samples"][0]["seq"], changed["samples"][1]["seq"] = 2, 1
        with self.assertRaisesRegex(ValueError, "sample_sequences"):
            subject.validate_capture(changed, expected)

    def test_local_fit_requires_a_reserved_quiet_capture_and_enough_windows(self):
        record = {"condition": "quiet", "role": "evaluation", "windows": windows([0] * 16), "source": {"path": "quiet.json"}}
        with self.assertRaisesRegex(ValueError, "reserved_quiet"):
            subject.fit_local(record, self.config)
        record["role"] = "calibration"
        threshold = subject.fit_local(record, self.config)
        self.assertGreater(threshold["enter"], threshold["exit"])
        record["windows"] = windows([0, None])
        with self.assertRaisesRegex(ValueError, "insufficient_calibration"):
            subject.fit_local(record, self.config)

    def test_confirmation_and_release_require_consecutive_windows_and_hold(self):
        result = subject.replay(windows([2, 2, 0, 0, 0]), {"enter": 1, "exit": 0.5}, self.config, confirmed=True)
        self.assertEqual(result, ["idle", "motion", "motion", "idle", "idle"])

    def test_unknown_window_resets_confirmation_and_active_hold(self):
        result = subject.replay(windows([2, None, 2, 2, None, 0]), {"enter": 1, "exit": 0.5}, self.config, confirmed=True)
        self.assertEqual(result, ["idle", "unknown", "idle", "motion", "unknown", "idle"])

    def test_discontinuous_timeline_does_not_join_confirmations(self):
        selected = windows([2, 2, 2])
        selected[1]["start_ms"], selected[1]["end_ms"] = 5000, 6000
        selected[2]["start_ms"], selected[2]["end_ms"] = 6000, 7000
        result = subject.replay(selected, {"enter": 1, "exit": 0.5}, self.config, confirmed=True)
        self.assertEqual(result, ["idle", "idle", "motion"])

    def test_low_action_coverage_is_unscorable_and_controls_use_full_interval(self):
        record = {"condition": "pass", "windows": windows([0] * 18)}
        states = ["idle"] * 18
        states[6:11] = ["motion", "unknown", "unknown", "idle", "idle"]
        self.assertEqual(subject.evaluate(record, states, self.config)["outcome"], "unscorable")
        record["condition"] = "quiet"
        states = ["motion"] + ["idle"] * 17
        self.assertEqual(subject.evaluate(record, states, self.config)["outcome"], "false_alert")

    def test_one_spike_moves_p90_but_not_the_median_of_adjacent_pairs(self):
        rows = [sample(stamp, index + 1) for index, stamp in enumerate(range(1000, 2000, 100))]
        rows[4]["p0"] = 20000
        window = subject.time_windows(rows, self.config)[0]
        self.assertEqual(window["median_score"], 0)
        self.assertGreater(window["score"], 0)

    def test_motion_held_from_before_the_cue_is_not_a_hit(self):
        record = {"condition": "near_hand", "windows": windows([0] * 18)[1:17]}
        states = ["idle"] * 16
        states[4:7] = ["motion"] * 3
        result = subject.evaluate(record, states, self.config)
        self.assertEqual(result["outcome"], "miss")
        self.assertIsNone(result["first_alert_after_cue_ms"])
        self.assertEqual(result["segments"]["before"]["entries"], 1)
        self.assertEqual(result["segments"]["target"]["entries"], 0)
        self.assertEqual(result["context"], "other_entries")
        states[:5] = ["unknown"] * 5
        result = subject.evaluate(record, states, self.config)
        self.assertEqual(result["context"], "incomplete_context")
        self.assertEqual(result["segments"]["before"]["ready"], 0)
        self.assertEqual(result["first_alert_after_cue_ms"], 1000)

    def test_marks_override_cue_in_reference_fit_and_scoring(self):
        report = capture("pass")
        report["transfer"]["live_rows"] = 150
        report["action_marks"] = {"basis": "operator_keys", "anchor": "first_live_usb_read",
                                  "interval_ms": [12250, 13400]}
        timing = subject.scoring_interval(report, self.config)
        rows = windows([0] * 12 + [2, 2] + [0] * 4)[1:17]
        positive = {"condition": "pass", "timing": timing, "windows": rows, "source": {}}
        negative = {"condition": "quiet", "windows": windows([0] * 18)[1:17], "source": {}}
        threshold = subject.fit_fixed([positive, negative], self.config)
        self.assertEqual(threshold["enter"], 1)
        result = subject.classify(positive, "fixed", threshold, self.config)
        self.assertEqual(result["first_alert_after_mark_ms"], 750)
        self.assertIsNone(result["first_alert_after_cue_ms"])
        self.assertEqual(result["scored_windows"], 2)
        self.assertEqual(result["peak_to_threshold"], 2)
        del positive["timing"]
        self.assertEqual(subject.classify(positive, "fixed", threshold, self.config)["outcome"], "miss")

    def test_missing_invalid_or_replay_only_marks_never_fall_back_to_cues(self):
        report = capture("near_hand")
        self.assertEqual(subject.scoring_interval(report, self.config)["basis"], "cue")
        report["transfer"]["live_rows"] = 1
        valid = {"basis": "operator_keys", "anchor": "first_live_usb_read", "interval_ms": [4000, 8000]}
        for marks in (None, {}, dict(valid, anchor="replay"),
                      *(dict(valid, interval_ms=bounds) for bounds in (
                          None, [5000], [2000, 1000], [900, 11000], [5000, 17001], [6000, 6000], [True, 9000]))):
            with self.subTest(marks=marks), self.assertRaises(ValueError):
                subject.scoring_interval(dict(report, action_marks=marks), self.config)
        report["action_marks"] = valid
        with self.assertRaisesRegex(ValueError, "unexpected_control"):
            subject.scoring_interval(dict(report, label="seated"), self.config)
        report["transfer"]["live_rows"] = 0
        with self.assertRaisesRegex(ValueError, "live_samples"):
            subject.scoring_interval(report, self.config)

    def test_rotation_uses_only_other_controls_and_reports_short_baselines(self):
        def control(number, scores):
            return {"condition": "quiet", "role": "calibration" if number == 0 else "evaluation",
                    "source": {"path": f"{number}.json"},
                    "windows": [dict(row, median_score=row["score"]) for row in windows(scores)]}
        records = [control(0, [1] * 15 + [4]), control(1, [2] * 16), control(2, [None] * 16)]
        checks = subject.calibration_checks(records, self.config)
        self.assertEqual([row["primary"] for row in checks], [True, False, False])
        self.assertEqual(checks[2]["excluded"], "insufficient_calibration_coverage")
        for row in checks[:2]:
            self.assertNotIn("fixed", row["methods"])
            result = row["methods"]["median_local"]["counts"]
            self.assertEqual(result["excluded_from_evaluation"], 1)
            self.assertEqual(result["false_alert"], 1)
            self.assertEqual(result["clear"], 0)
            self.assertEqual(result["unscorable"], 1)

    def test_invalid_config_is_rejected(self):
        for update in ({"bin_ms": 0}, {"minimum_coverage": 1.1}, {"mad_floor": float("nan")},
                       {"cue_ms": [0, 11000]}, {"enter_windows": True}, {"unexpected": 1}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                subject.validate_config({**self.config, **update})

    def make_manifest(self, root, *, evaluation_power=200):
        sessions = []
        for identifier in ("reference", "other"):
            folder = root / identifier
            folder.mkdir(exist_ok=True)
            attempts = []
            for label in ("quiet", "pass"):
                name = f"{identifier}/{label}.json"
                (root / name).write_text(json.dumps(capture(label, active_power=evaluation_power)), encoding="utf-8")
                attempts.append({"report": name, "condition": label, "confirmed": True, "status": "completed"})
            attempts.append({"report": f"{identifier}/failed.json", "condition": "seated", "confirmed": False,
                             "status": "display_regression"})
            guide = {"attempts": attempts, "boot_id": "boot-test", "app_elf_sha256": "a" * 64, "phase": "failed"}
            (folder / "guide.json").write_text(json.dumps(guide), encoding="utf-8")
            sessions.append({"id": identifier, "name": {"zh": identifier, "en": identifier}, "context": {},
                             "index": f"{identifier}/guide.json", "guide": f"{identifier}/guide.json",
                             "device_id": "device-test", "calibration": f"{identifier}/quiet.json"})
        path = root / "manifest.json"
        path.write_text(json.dumps({"schema": "deskbot.csi_replay_inputs/v1", "sessions": sessions,
                                    "reference_session": "reference", "references": []}), encoding="utf-8")
        return path

    def test_full_replay_keeps_calibration_and_reference_fit_out_of_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = self.make_manifest(root)
            with patch.object(subject, "ROOT", root):
                report = subject.build_report(manifest)
            self.assertEqual(report["summary"], {"captures": 4, "frames": 720, "excluded": 2})
            self.assertEqual(report["sessions"][0]["counts"]["fixed"]["excluded_from_evaluation"], 2)
            for session in report["sessions"]:
                self.assertEqual(session["counts"]["local"]["excluded_from_evaluation"], 1)
                self.assertEqual(session["counts"]["confirmed"]["hit"], 1)
                self.assertIn("capture_status_display_regression", session["excluded"][0]["reasons"])
            before = report["sessions"][1]["thresholds"]["local"]
            (root / "other/pass.json").write_text(json.dumps(capture("pass", active_power=20000)), encoding="utf-8")
            with patch.object(subject, "ROOT", root):
                changed = subject.build_report(manifest)
            self.assertEqual(before, changed["sessions"][1]["thresholds"]["local"])

    def test_mixed_paths_same_layout_marked_and_legacy_actions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = self.make_manifest(root)
            guide_path = root / "other/guide.json"
            guide = json.loads(guide_path.read_bytes())
            guide["attempts"][1]["pass_kind"] = "desk_pass"
            guide["attempts"].append(dict(guide["attempts"][1], pass_kind="crossing", report="other/cross.json"))
            guide_path.write_text(json.dumps(guide), encoding="utf-8")
            marked = capture("pass")
            marked["transfer"]["live_rows"] = 100
            marked["action_marks"] = {"basis": "operator_keys", "anchor": "first_live_usb_read",
                                      "interval_ms": [6200, 9400]}
            path = root / "other/cross.json"
            path.write_text(json.dumps(marked), encoding="utf-8")
            with patch.object(subject, "ROOT", root):
                report = subject.build_report(manifest)
                self.assertEqual(report["scope"]["operator_marked_actions"], 1)
                groups = report["sessions"][1]["by_activity"]["median_local"]
                self.assertEqual([groups[k]["hit"] for k in ("desk_pass", "crossing")], [1, 1])
                marked["probe"][0]["channel"] = 11
                path.write_text(json.dumps(marked), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "radio_channel_changed"):
                    subject.build_report(manifest)

    def test_output_is_self_contained_escapes_html_and_protects_inputs(self):
        report = {"manifest": {"path": "contracts/csi-replay.v1.json"}, "sessions": [], "text": "</script><script>bad()</script>"}
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            subject.write_report(report, output)
            page = (output / "index.html").read_text(encoding="utf-8")
            self.assertNotIn(report["text"], page)
            self.assertIn("\\u003c/script>", page)
            self.assertNotIn("/* REPLAY_DATA */", page)
            self.assertEqual(json.loads((output / "report.json").read_bytes()), report)
        with self.assertRaisesRegex(ValueError, "contains_replay_inputs"):
            subject.write_report(report, subject.ROOT / "contracts")

    def test_workbench_serves_only_the_registered_report_files_after_origin_check(self):
        spec = importlib.util.spec_from_file_location("csi_workbench_fixture", subject.ROOT / "scripts/serve-deskbot-shell-workbench.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for path, filename in (("/sensors/csi/", "index.html"), ("/sensors/csi/report.json?download=1", "report.json")):
            handler = object.__new__(module.Handler)
            handler.path, handler.allowed, handler.reply = path, Mock(return_value=True), Mock()
            handler.do_GET()
            handler.allowed.assert_called_once()
            self.assertEqual(handler.reply.call_args.args[0], 200)
            self.assertEqual(handler.reply.call_args.args[1], (subject.ROOT / "artifacts/csi-replay" / filename).read_bytes())
            handler.allowed.return_value = False
            handler.reply.reset_mock()
            handler.do_GET()
            handler.reply.assert_not_called()


if __name__ == "__main__":
    unittest.main()
