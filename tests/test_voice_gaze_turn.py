"""Protect the evidence boundaries of the voice-turn development example."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from protocol.voice_gaze_turn import VoiceGazeObservation, summarize


ROOT = Path(__file__).resolve().parents[1]
APP = "a" * 64
DEVICE = "device-" + "1" * 32
BOOT = "boot-" + "2" * 32
ANGLE = b"I (1260) EchoBase: Set echo base angle: 45\n"
TURN = b"I (1261) AudioAnalysis: Voice turn: angle=45.50 lcd_done_ms=1250 uart_ms=1260 result=ESP_OK\n"
BASE_RECEIPT = b"I (500) Control Serial: Received target angle: 45, current 90.0, delta -45.0\n"
BASE_DONE = b"I (620) Control Serial: Base rotated to absolute angle: 45 degrees\n"


def hello(*, tick=1000, app=APP, device=DEVICE, boot=BOOT, sequence=1):
    value = dict(
        schema="deskbot.device_link/v1", message_type="hello", device_id=device, boot_id=boot,
        sequence=sequence, uptime_ms=tick - 190,
        firmware=dict(edition="E3b", version="v1", app_elf_sha256=app),
        hardware=dict(chip="esp32s3", board="esp_vocat", flash_bytes=33554432, psram_bytes=16777216),
        capabilities=["device_identity"], transport="usb_console", controls_available=False,
        catalog_id=None, limits=dict(max_frame_bytes=2048, hello_interval_ms=10000),
    )
    return f"I ({tick}) DeskBotLink: {json.dumps(value)}\r\n".encode()


class VoiceGazeTurnTests(unittest.TestCase):
    def observe(self, *lines):
        obs = VoiceGazeObservation(APP, clock=lambda: 0)
        obs.link("connected", "COM4")
        for line in lines:
            split = len(line) // 2
            obs.feed(line[:split])
            obs.feed(line[split:])
        return obs

    def test_the_first_missing_step_follows_the_available_evidence(self):
        cases = [
            ((), "lateral_direction", "no_direction_event"),
            ((b"I (1200) AudioAnalysis: Estimated direction: 90.00\n",),
             "lateral_direction", "center_only"),
            ((b"I (1200) AudioAnalysis: Estimated direction: 45.00\n",),
             "gaze_turn", "lateral_tracker_output_without_gaze_turn"),
            ((TURN,), "angle_api", "angle_call_missing"),
            ((ANGLE, TURN), "physical_observation", "eye_and_base_motion_unverified"),
        ]
        for lines, stage, reason in cases:
            with self.subTest(stage=stage, reason=reason):
                report = summarize(self.observe(hello(), *lines), "left")
                self.assertEqual((report["result"], report["first_missing_step"], report["reason"]),
                                 ("pending", stage, reason))

    def test_order_uses_the_app_clock_and_handles_zero_and_wrap(self):
        for completed, called, reason, milliseconds in [
            (900, 1260, "eye_and_base_motion_unverified", 360),
            (1260, 1260, "eye_and_base_motion_unverified", 0),
            (4294967290, 10, "eye_and_base_motion_unverified", 16),
            (0, 1260, "lcd_fallback", None),
            (1264, 1260, "lcd_after_angle_api_or_invalid_time", None),
        ]:
            with self.subTest(completed=completed, called=called):
                turn = TURN.replace(b"lcd_done_ms=1250 uart_ms=1260",
                                    f"lcd_done_ms={completed} uart_ms={called}".encode())
                report = summarize(self.observe(hello(), ANGLE, turn), "left")
                self.assertEqual(report["reason"], reason)
                self.assertEqual(report["eye_and_angle_api"]["turns"][0]["lcd_to_api_ms"], milliseconds)

    def test_ambiguous_or_wrong_angle_cannot_back_a_successful_trial(self):
        cases = [
            ((ANGLE, ANGLE, TURN), "multiple_direction_paths_or_angle_calls"),
            ((ANGLE, TURN, TURN), "multiple_direction_paths_or_angle_calls"),
            ((TURN, ANGLE), "angle_call_unmatched"),
            ((ANGLE.replace(b"(1260)", b"(150)"), hello(tick=200, sequence=2), TURN),
             "events_outside_fresh_identity"),
            ((ANGLE, TURN.replace(b"(1261)", b"(3000)")), "angle_call_unmatched"),
            ((ANGLE.replace(b": 45", b": 46"), TURN), "angle_call_unmatched"),
        ]
        for lines, reason in cases:
            with self.subTest(lines=lines):
                report = summarize(self.observe(hello(), *lines), "left", physical_status="passed",
                                   physical_note="Observed a turn in this trial.")
                self.assertEqual(report["reason"], reason)
                self.assertFalse(report["eye_and_angle_api"]["matching_angle_call"])

    def test_base_records_are_optional_and_never_prove_physical_motion(self):
        obs = self.observe(hello(), ANGLE, TURN)
        no_base = summarize(obs, "left")
        self.assertEqual(no_base["base"]["status"], "not_provided")
        report = summarize(obs, "left", base_lines=[BASE_RECEIPT, BASE_DONE])
        self.assertEqual(report["base"]["status"], "motor_completion_consistent")
        self.assertEqual(report["first_missing_step"], "physical_observation")
        partial = summarize(obs, "left", base_lines=[BASE_RECEIPT])
        self.assertEqual(partial["first_missing_step"], "base_execution")
        self.assertEqual(summarize(obs, "left", base_lines=[BASE_DONE], physical_status="passed",
                                   physical_note="Observed a turn.")["first_missing_step"], "base_receipt")
        for base in ([BASE_DONE], [BASE_DONE, BASE_RECEIPT], [BASE_RECEIPT, BASE_RECEIPT, BASE_DONE]):
            with self.subTest(base=base):
                result = summarize(obs, "left", base_lines=base)
                self.assertEqual(result["base"]["status"], "base_evidence_unmatched")
                self.assertEqual(result["first_missing_step"], "base_receipt")
        warn = b"\x1b[33mW (504) Control Serial: Ignoring motor command while base homing is incomplete\x1b[0m\n"
        self.assertEqual(summarize(obs, "left", base_lines=[warn])["reason"], "base_logged_warning")
        self.assertEqual(summarize(obs, "left", physical_status="passed",
                                   physical_note="Eyes moved left first, then the shell turned.")["result"],
                         "passed")

    def test_stale_or_changed_identity_invalidates_the_trial(self):
        cases = [
            ((hello(app="b" * 64),), "unexpected_app"),
            ((hello(), ANGLE, TURN, hello(tick=1500, boot="boot-" + "3" * 32)),
             "device_or_boot_changed"),
            ((hello(), hello(tick=1400, device="device-" + "4" * 32)), "device_or_boot_changed"),
            ((hello(), b"ESP-ROM:esp32s3-20210327\n"), "device_or_boot_changed"),
            ((hello(), TURN.replace(b"(1261)", b"(32000)")), "events_outside_fresh_identity"),
            ((ANGLE, hello(), TURN), "events_outside_fresh_identity"),
        ]
        for lines, reason in cases:
            with self.subTest(reason=reason, lines=len(lines)):
                report = summarize(self.observe(*lines), "left")
                self.assertEqual((report["result"], report["reason"]), ("inconclusive", reason))

    def test_optional_observer_note_is_required_for_physical_acceptance(self):
        obs = self.observe(hello(), ANGLE, TURN)
        with self.assertRaisesRegex(ValueError, "a note"):
            summarize(obs, "left", physical_status="passed")
        with self.assertRaisesRegex(ValueError, "speaker side"):
            summarize(obs, base_lines=[BASE_RECEIPT])
        result = summarize(obs, "left", physical_status="failed", physical_note="No physical motion.")
        self.assertEqual((result["result"], result["first_missing_step"]),
                         ("failed", "physical_observation"))

    def test_cli_replay_pins_the_app_and_writes_a_usable_report(self):
        with tempfile.TemporaryDirectory() as folder:
            saved = Path(folder) / "serial.log"
            output = Path(folder) / "report.json"
            saved.write_bytes(hello() + ANGLE + TURN)
            run = subprocess.run(
                [sys.executable, "-B", str(ROOT / "scripts/voice-gaze-turn.py"), "replay",
                 "--log", str(saved), "--app", APP, "--side", "left", "--output", str(output)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True, timeout=15,
            )
            self.assertIn(str(output), run.stdout)
            report = json.loads(output.read_bytes())
            self.assertEqual(report["identity"], dict(device_id=DEVICE, boot_id=BOOT, app_elf_sha256=APP))
            self.assertEqual(report["first_missing_step"], "physical_observation")
            self.assertEqual(report["evidence"]["body_log"], str(saved.resolve()))
