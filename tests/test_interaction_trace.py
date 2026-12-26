"""Exercise registered paths through the module CLI and existing log parser."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from scripts.build_log import ROOT
from scripts.interaction_trace import build_contract, guide_examples, replay_trace, select_step
from tests.test_voice_gaze_turn import APP, ANGLE, TURN, BASE_RECEIPT, BASE_DONE, hello


PRESS = b"I (1200) Touch: Press down:0\n"
REACTION = b"I (1210) Touch: Head touch response: happy\n"
TRIPLE = (PRESS + b"I (1350) Touch: Press down:1\nI (1500) Touch: Press down:2\n"
          b"I (1500) Touch: Triple PRESS_DOWN detected!\n")
WAKE = "I (1600) Application: Wake word detected: 我在摸你猫头\n".encode("utf-8")
LISTEN = b"I (1610) Application: STATE: listening\n"


class InteractionTraceTests(unittest.TestCase):
    def test_registered_paths_have_resolvable_sources_and_scoped_queries(self):
        contract = build_contract()
        self.assertEqual(set(contract["scenarios"]), {"head-touch", "touch-chat", "voice-turn"})
        for scenario in contract["scenarios"].values():
            for step in scenario["steps"]:
                self.assertTrue((ROOT / step["source"]).is_file(), step["source"])
        selected = select_step(build_contract("touch-chat"), "listening")
        self.assertEqual([step["id"] for step in selected["scenarios"]["touch-chat"]["steps"]], ["listening"])
        with self.assertRaisesRegex(ValueError, "unknown trace step"):
            select_step(contract, "missing")

    def test_touch_and_chat_end_at_their_physical_observation(self):
        for scenario, lines, expected in [
            ("head-touch", PRESS + REACTION, "screen_observation"),
            ("touch-chat", TRIPLE + WAKE + LISTEN, "voice_observation"),
            ("touch-chat", TRIPLE + WAKE, "listening"),
            ("touch-chat", TRIPLE, "wake_request"),
        ]:
            with self.subTest(scenario=scenario, expected=expected):
                report = replay_trace([hello(), lines], scenario, APP)
                self.assertEqual(report["first_missing_step"], expected)
                self.assertEqual(report["result"], "pending")
                events = [event for step in report["steps"] for event in step["events"]]
                self.assertTrue(all(event["line_number"] > 1 and event["clock"] == "body" for event in events))

    def test_chat_requires_an_ordered_touch_wake_and_listening(self):
        for lines, expected in [
            (TRIPLE + LISTEN + WAKE, "listening"),
            (TRIPLE + WAKE + b"I (1601) Application: STATE: idle\n" + LISTEN, "listening"),
            (TRIPLE + WAKE.replace("我在摸你猫头".encode(), b"other") + LISTEN, "wake_request"),
            (TRIPLE.replace(b"(1200)", b"(3000)") + WAKE + LISTEN, "head_press"),
            (TRIPLE.replace(b"Press down:1", b"Press down:0") + WAKE + LISTEN, "head_press"),
        ]:
            with self.subTest(expected=expected, lines=lines):
                self.assertEqual(replay_trace([hello(), lines], "touch-chat", APP)["first_missing_step"], expected)

    def test_mixed_triggers_stale_identity_and_reboots_remain_visible(self):
        cases = [
            ("head-touch", [hello(), PRESS + REACTION + PRESS], "isolated_trial"),
            ("touch-chat", [hello(), TRIPLE + WAKE + LISTEN + WAKE], "isolated_trial"),
            ("head-touch", [hello(app="b" * 64), PRESS], "device_observation"),
            ("head-touch", [hello(), PRESS + REACTION, hello(tick=2000, boot="boot-" + "3" * 32)], "device_observation"),
            ("head-touch", [PRESS, hello(), REACTION], "device_observation"),
            ("head-touch", [hello(), PRESS.replace(b"(1200)", b"(32000)")], "device_observation"),
            ("head-touch", [hello(), PRESS * 65], "device_observation"),
        ]
        for scenario, lines, expected in cases:
            with self.subTest(expected=expected):
                result = replay_trace(lines, scenario, APP)
                self.assertEqual(result["first_missing_step"], expected)
                self.assertEqual(result["result"], "inconclusive")

    def test_gaze_reuses_existing_lcd_and_base_matching(self):
        report = replay_trace([hello(), ANGLE, TURN], "voice-turn", APP, side="left",
                              base_lines=[BASE_RECEIPT, BASE_DONE])
        self.assertEqual(report["first_missing_step"], "physical_observation")
        self.assertEqual(report["source_sha256"]["base"], sha256(BASE_RECEIPT + BASE_DONE).hexdigest())
        by_id = {step["id"]: step for step in report["steps"]}
        self.assertEqual(by_id["base_execution"]["events"][0]["clock"], "base")
        fallback = replay_trace([hello(), ANGLE, TURN.replace(b"lcd_done_ms=1250", b"lcd_done_ms=0")],
                                "voice-turn", APP, side="left")
        self.assertEqual((fallback["result"], fallback["first_missing_step"]), ("failed", "eye_frame"))
        report = select_step(report, "angle_api")
        self.assertEqual(len(report["steps"]), 1)
        self.assertEqual(report["first_missing_step"], "physical_observation")

    def test_raw_digest_and_line_numbers_survive_chunking(self):
        log = hello() + PRESS + REACTION + b"unrelated tail\n"
        chunks = [log[index:index + 11] for index in range(0, len(log), 11)]
        report = replay_trace(chunks, "head-touch", APP)
        self.assertEqual(report["source_sha256"]["body"], sha256(log).hexdigest())
        reaction = next(step for step in report["steps"] if step["id"] == "expression_dispatch")
        self.assertEqual(reaction["events"][0]["line_number"], 3)

    def test_visual_examples_are_generated_by_the_same_replay(self):
        examples = guide_examples()
        self.assertEqual(examples["source_kind"], "fixed_input")
        self.assertEqual(len(examples["examples"]), 5)
        self.assertEqual(examples["examples"][-1]["report"]["result"], "failed")

    def test_module_cli_queries_and_exports_a_replay(self):
        command = [sys.executable, "-B", str(ROOT / "scripts/dev-module.py"), "daily-interaction", "trace"]
        run = subprocess.run([*command, "--scenario", "touch-chat", "--step", "listening"],
                             cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
        contract = json.loads(run.stdout)
        self.assertEqual(contract["scenarios"]["touch-chat"]["steps"][0]["id"], "listening")
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "serial.log"
            output = Path(folder) / "nested" / "report.json"
            log.write_bytes(hello() + TRIPLE + WAKE + LISTEN)
            run = subprocess.run([*command, "--scenario", "touch-chat", "--app", APP,
                                  "--log", str(log), "--output", str(output)],
                                 cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
            report = json.loads(output.read_bytes())
            self.assertEqual(report["first_missing_step"], "voice_observation")
            self.assertEqual(report["evidence"]["body_log"], str(log.resolve()))
            for target in (log, log.with_suffix(".json")):
                source = log if target == log else log.with_suffix(".tmp")
                source.write_bytes(log.read_bytes())
                before = source.read_bytes()
                rejected = subprocess.run([*command, "--scenario", "touch-chat", "--app", APP,
                                            "--log", str(source), "--output", str(target)],
                                           cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(rejected.returncode, 2)
                self.assertIn("overwrite an input", rejected.stderr)
                self.assertEqual(source.read_bytes(), before)

    def test_cli_rejects_missing_identity_wrong_scenario_and_inapplicable_flags(self):
        command = [sys.executable, "-B", str(ROOT / "scripts/dev-module.py")]
        for arguments, message in [
            (["daily-interaction", "trace", "--scenario", "missing"], "unknown interaction scenario"),
            (["daily-interaction", "trace", "--log", "serial.log"], "requires --log, --scenario and --app"),
            (["daily-interaction", "trace", "--app", APP], "require a trace --log"),
            (["daily-interaction", "check", "--scenario", "touch-chat"], "apply to trace"),
            (["display-menu", "trace"], "has no interaction trace"),
        ]:
            with self.subTest(arguments=arguments):
                result = subprocess.run([*command, *arguments], cwd=ROOT, capture_output=True,
                                        text=True, encoding="utf-8")
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
