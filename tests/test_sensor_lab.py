import io
import unittest
from unittest.mock import Mock, patch

from scripts.sensor_lab import ActionMarks, SensorObservation, summarize
from protocol import studio_sensor_lab as contract


class ActionMarksTests(unittest.TestCase):
    def setUp(self):
        self.pending = ["1", "2"]
        keys = Mock()
        keys.kbhit.side_effect = lambda: bool(self.pending)
        keys.getwch.side_effect = lambda: self.pending.pop(0)
        self.marks = ActionMarks(keys)
        self.marks.start(50)

    def press(self, stamp, keys):
        self.pending.extend(keys)
        with patch("scripts.sensor_lab.monotonic", return_value=50 + stamp), patch("builtins.print"):
            self.marks.poll()

    def test_stale_early_repeated_and_reversed_keys_do_not_contaminate_interval(self):
        self.press(0.4, "1")
        self.press(4, "2")
        self.press(5.875, "11")
        self.press(5.875, "2")
        self.press(10.25, "2")
        report = {"status": "completed"}
        self.marks.annotate(report)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["action_marks"]["interval_ms"], [5875, 10250])
        self.assertEqual(report["action_marks"]["anchor"], "first_live_usb_read")

    def test_late_mark_invalidates_round_and_preserves_existing_display_error(self):
        self.press(6, "1")
        self.press(17.3, "2")
        for original, expected in (("completed", "action_marks_incomplete"), ("display_regression", "display_regression")):
            report = {"status": original}
            self.marks.annotate(report)
            self.assertEqual(report["status"], expected)
            self.assertEqual(report["action_marks"]["interval_ms"], [6000])


class SensorLabParsingTests(unittest.TestCase):
    def observation(self, mode):
        return SensorObservation(io.StringIO(), mode=mode, expected_app="a" * 64)

    def test_peer_packet_uses_the_firmware_magic_and_little_endian_identifier(self):
        self.assertEqual(contract.peer_packet(0x12345678), b"DBP" + bytes([1, 0x78, 0x56, 0x34, 0x12]))
        for identifier in (0, -1, 0x100000000, True):
            with self.assertRaisesRegex(ValueError, "peer_identifier"):
                contract.peer_packet(identifier)

    def test_peer_channel_is_a_single_correlated_capture_stage(self):
        observation = self.observation("peer")
        observation.request_id = "sensor-test"
        observation.begin = {"duration_ms": contract.PEER_DURATION_MS}
        observation._record("peer_stage", "stage=channel status=6", 1000)
        observation._record("peer_stage", "stage=local status=305419896", 1010)
        self.assertEqual(observation.stages[0]["status"], 6)
        with self.assertRaisesRegex(ValueError, "unexpected_peer_stage"):
            observation._record("peer_stage", "stage=channel status=11", 1020)

    def test_imu_capture_requires_correlated_samples_and_a_matching_end_count(self):
        observation = self.observation("imu")
        observation.request_id = "sensor-test"
        observation.begin = {"duration_ms": 18000}
        observation._record("sample", "t_ms=20 ax=0 ay=0 az=8192 gx=0 gy=0 gz=0", 1000)
        observation._record("sample", "t_ms=40 ax=0 ay=0 az=8192 gx=0 gy=0 gz=0", 1020)
        observation._record("end",
                            "reason=completed samples=2 errors=0 dropped=0 internal_free=20000 dma_largest=8000",
                            1030)
        self.assertEqual(observation.capture_status(), "capture_start_unconfirmed")
        self.assertEqual(observation.end["samples"], len(observation.rows))
        self.assertEqual(summarize("imu", observation.rows)["effective_hz"], 50.0)

    def test_imu_rejects_out_of_range_samples_and_duplicate_fields(self):
        observation = self.observation("imu")
        observation.begin = {"duration_ms": 18000}
        with self.assertRaisesRegex(ValueError, "sample_out_of_range"):
            observation._record("sample", "t_ms=20 ax=0 ay=0 az=40000 gx=0 gy=0 gz=0", 1000)
        with self.assertRaisesRegex(ValueError, "duplicate_sample_field"):
            observation._record("sample", "t_ms=20 t_ms=30 ax=0 ay=0 az=0 gx=0 gy=0 gz=0", 1000)

    def test_imu_keeps_initialization_stage_statuses(self):
        observation = self.observation("imu")
        observation.begin = {"duration_ms": 18000}
        observation._record("imu_stage", "stage=probe status=0", 1000)
        observation._record("imu_stage", "stage=load_config status=-2", 1010)
        self.assertEqual(observation.stages[0]["stage"], "probe")
        self.assertEqual(observation.stages[1]["status"], -2)

    def test_csi_summary_groups_radio_formats(self):
        rows = [
            dict(t_ms=0, rssi=-50, format=0, **{f"p{index}": 100 for index in range(8)}),
            dict(t_ms=100, rssi=-49, format=0, **{f"p{index}": 400 for index in range(8)}),
            dict(t_ms=200, rssi=-42, format=1, **{f"p{index}": 1600 for index in range(8)}),
        ]
        result = summarize("csi", rows)
        self.assertEqual(result["count"], 3)
        self.assertEqual(sorted(result["by_format"]), [0, 1])
        self.assertEqual(result["by_format"][0]["count"], 2)
        self.assertEqual(result["by_format"][1]["relative_amplitude_stddev"], 0)

    def test_completed_status_requires_end_and_complete_logged_samples(self):
        observation = self.observation("csi")
        observation.request_id = "sensor-test"
        observation.receipt = {"state": "ready", "reason": "sensor_started"}
        observation.begin = {"duration_ms": 18000}
        observation._record("sample", "t_ms=20 rssi=-45 format=0 p0=10 p1=10 p2=10 p3=10 p4=10 p5=10 p6=10 p7=10", 1000)
        observation._record("end",
                            "reason=completed samples=1 errors=0 dropped=0 internal_free=20000 dma_largest=8000",
                            1010)
        self.assertEqual(observation.capture_status(), "post_capture_display_unconfirmed")
        observation.display_samples.append({"at_ms": 1020})
        self.assertEqual(observation.capture_status(), "completed")
        observation.rows.clear()
        self.assertEqual(observation.capture_status(), "capture_incomplete")

    def csi_transfer(self):
        observation = self.observation("csi")
        observation.request_id = "sensor-test"
        observation.receipt = {"state": "ready", "reason": "sensor_started"}
        observation._record(
            "begin", "mode=csi duration_ms=18000 internal_free=20000 dma_largest=8000 numbered=1", 1000)
        return observation

    def csi_row(self, sequence):
        return (f"seq={sequence} t_ms={sequence * 100} rssi=-45 format=1 agc=20 fft=-2 first_word_invalid=1 "
                "p0=10 p1=10 p2=10 p3=10 p4=10 p5=10 p6=10 p7=10")

    def end_csi_transfer(self, observation, samples):
        observation._record(
            "end", f"reason=completed samples={samples} errors=0 dropped=0 internal_free=20000 dma_largest=8000",
            19000)
        observation.display_samples.append({"at_ms": 19010})

    def test_csi_replay_recovers_missing_live_rows_and_deduplicates(self):
        observation = self.csi_transfer()
        observation._record("sample", self.csi_row(2), 1200)
        observation._record("replay", self.csi_row(1), 18000)
        observation._record("replay", self.csi_row(2), 18010)
        self.end_csi_transfer(observation, 2)
        self.assertEqual(observation.capture_status(), "completed")
        self.assertEqual([row["seq"] for row in observation.rows], [1, 2])
        self.assertEqual(observation.replay_sequences - observation.live_sequences, {1})

    def test_csi_sequence_gap_fails_even_when_the_total_count_matches(self):
        observation = self.csi_transfer()
        observation._record("sample", self.csi_row(1), 1100)
        observation._record("replay", self.csi_row(3), 18010)
        self.end_csi_transfer(observation, 2)
        self.assertEqual(observation.capture_status(), "capture_incomplete")

    def test_csi_replay_preserves_original_row_and_rejects_conflicts(self):
        observation = self.csi_transfer()
        observation._record("sample", self.csi_row(1), 1100)
        with self.assertRaisesRegex(ValueError, "conflicting_csi_replay"):
            observation._record("replay", self.csi_row(1).replace("rssi=-45", "rssi=-44"), 18000)
        self.assertEqual(observation.rows[0]["rssi"], -45)

    def test_csi_numbered_payload_validates_gain_flags_and_capture_bounds(self):
        for field, replacement in (("seq=1", "seq=451"), ("agc=20", "agc=256"),
                                   ("fft=-2", "fft=-129"), ("first_word_invalid=1", "first_word_invalid=2")):
            with self.subTest(field=field):
                observation = self.csi_transfer()
                with self.assertRaisesRegex(ValueError, "sample_out_of_range"):
                    observation._record("sample", self.csi_row(1).replace(field, replacement), 1100)

    def test_replay_requires_numbered_csi_capture(self):
        observation = self.observation("csi")
        observation.begin = {"duration_ms": 18000}
        with self.assertRaisesRegex(ValueError, "sample_outside_capture"):
            observation._record("replay", self.csi_row(1), 1100)

    def test_sensor_lines_preserve_correlated_payload_in_evidence(self):
        observation = self.csi_transfer()
        observation.link("connected", "COM4", "sensor_lab")
        message = f"sample id=sensor-test {self.csi_row(1)}"
        observation.feed(f"\x1b[32mI (1100) SensorLab: {message}\x1b[0m\r\n".encode())
        self.assertEqual(observation.rows[0]["seq"], 1)
        self.assertIn(message, observation.evidence.getvalue())
        self.assertEqual(observation.invalid_sensor_lines, 0)

    def test_malformed_sensor_log_is_preserved_and_marks_capture_incomplete(self):
        observation = self.csi_transfer()
        observation.link("connected", "COM4", "sensor_lab")
        malformed = f"I (broken) SensorLab: sample id=sensor-test {self.csi_row(1)}"
        observation.feed((malformed + "\r\n").encode())
        observation._record("replay", self.csi_row(1), 18000)
        self.end_csi_transfer(observation, 1)
        self.assertIn(malformed, observation.evidence.getvalue())
        self.assertEqual(observation.invalid_sensor_lines, 1)
        self.assertEqual(observation.capture_status(), "capture_incomplete")

    def test_csi_end_count_is_bounded_before_building_the_sequence_report(self):
        observation = self.csi_transfer()
        with self.assertRaisesRegex(ValueError, "sample_count_out_of_range"):
            self.end_csi_transfer(observation, 0xFFFFFFFF)
        self.assertIsNone(observation.end)

    def test_csi_summary_keeps_gain_changes_separate(self):
        observation = self.csi_transfer()
        observation._record("sample", self.csi_row(1), 1100)
        observation._record("sample", self.csi_row(2).replace("agc=20", "agc=21"), 1200)
        summary = summarize("csi", observation.rows)["by_format"][1]
        self.assertEqual(summary["gain_transitions"], 1)
        self.assertEqual([row["agc"] for row in summary["gain_states"]], [20, 21])

    def test_display_failure_takes_priority_over_missing_end_or_corrupt_rows(self):
        for counter in ("display_errors", "uncompleted_tiles"):
            with self.subTest(counter=counter):
                observation = self.csi_transfer()
                observation.invalid_sensor_lines = 1
                setattr(observation, counter, 1)
                self.assertEqual(observation.capture_status(), "display_regression")


if __name__ == "__main__":
    unittest.main()
