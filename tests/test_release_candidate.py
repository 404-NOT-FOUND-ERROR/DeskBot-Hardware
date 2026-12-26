import json
import subprocess
import sys
import unittest
from copy import deepcopy
from pathlib import Path

from scripts.release_candidate import build_candidate, validate, recovery_snapshot, published, load_json


ROOT = Path(__file__).resolve().parents[1]


class ReleaseCandidateTests(unittest.TestCase):
    def test_real_offline_build_contains_no_installation_or_performance_claims(self):
        candidate = load_json(ROOT / "docs/esp-design/release-offline-20261224.json")
        self.assertEqual(validate(candidate)["status"], "built")
        self.assertEqual(candidate["build"]["recipe"], "offline-ci")
        self.assertTrue(all(candidate[k] is None for k in ("installation", "performance", "recovery")))
        installed, chart = published()
        self.assertNotEqual(installed["build"]["app_elf_sha256"], candidate["build"]["app_elf_sha256"])
        with self.assertRaises(ValueError):
            validate(candidate, chart)
        for field in ("installation", "performance", "recovery"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate(candidate | {field: installed[field]})
        for field in ("install", "voice_checks", "manual_screen", "manual_three_round_voice"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate(candidate | {"gates": candidate["gates"] | {field:"failed"}})

    def test_recovery_attempt_does_not_publish_logs_commands_or_old_acceptance(self):
        for attempt in ("failed", "running"):
            candidate = load_json(ROOT / "docs/esp-design/release-offline-20261224.json")
            candidate["build"]["recipe"] = "diagnostic"
            device = dict(live_run="tmp/local-run", rollback_edition="build-aaaaaaaa",
                          recovery=dict(result=attempt, write_scope="app-only", run="tmp/local-run",
                                        error="private log details", log="private filename"))
            recovery_snapshot(device, candidate)
            self.assertEqual(validate(candidate)["status"], "recovery-" + attempt)
            self.assertNotIn("private", json.dumps(candidate))
            self.assertNotIn("command", candidate["recovery"])
            candidate["gates"]["manual_screen"] = "passed"
            with self.assertRaises(ValueError):
                validate(candidate)

    def test_mixed_version_or_false_final_acceptance_is_rejected(self):
        record, comparison = published()
        for key in ("app_elf_sha256","boot_id"):
            chart = deepcopy(comparison)
            chart["candidate"][key] = "wrong"
            with self.assertRaises(ValueError):
                validate(record, chart)
        for field in ("task_run", "candidate_id"):
            with self.assertRaises(ValueError):
                validate(record | {field:"task-12345678"})
        record["status"] = "installed-accepted"
        record["performance"].update(status="passed", counts={"passed":48})
        record["gates"].update(manual_screen="passed", manual_three_round_voice="passed", performance="passed")
        with self.assertRaises(ValueError):
            validate(record, comparison)

    def test_current_candidate_binds_build_shape_voice_and_recovery(self):
        candidate = build_candidate()
        result = validate(candidate)
        self.assertTrue(result["valid"])
        self.assertEqual(candidate["shape"]["role_id"], "airboat-face-v1")
        self.assertEqual(candidate["shape"]["canvas"], 360)
        self.assertEqual(candidate["shape"]["semantics"], 29)
        self.assertEqual(candidate["motion"]["performances"], 19)
        self.assertEqual(candidate["motion"]["semantic_count"], 29)
        self.assertEqual(candidate["motion"]["sparse_poses"], 148)
        self.assertEqual(candidate["motion"]["aliases"], 10)
        self.assertEqual(candidate["build"]["recipe"], "diagnostic")
        self.assertTrue(candidate["voice"]["session_watchdog"])
        self.assertEqual(candidate["gates"]["install"], "passed")
        self.assertTrue(candidate["installation"]["nvs_preserved"])
        self.assertEqual(candidate["status"], "installed-awaiting-validation")
        self.assertTrue(candidate["installation"]["installed_app_matches_candidate"])
        self.assertEqual(candidate["sources"]["package_report_sha256"],
                         candidate["installation"]["pinned_package_report_sha256"])
        self.assertIn("recover " + candidate["installation"]["task_run"], candidate["recovery"]["command"])
        self.assertEqual(candidate["performance"]["checks"], 48)

    def test_candidate_reports_manual_acceptance_and_performance_followup(self):
        candidate = build_candidate()
        result = validate(candidate)
        self.assertEqual(candidate["status"], "installed-awaiting-validation")
        self.assertTrue(candidate["installation"]["installed_app_matches_candidate"])
        self.assertTrue(candidate["installation"]["resource_partition_preserved"])
        self.assertTrue(candidate["installation"]["nvs_preserved"])
        self.assertEqual(result["manual_pending"], [])
        self.assertEqual(candidate["gates"]["manual_screen"], "passed")
        self.assertEqual(candidate["gates"]["manual_three_round_voice"], "passed")
        self.assertEqual(candidate["performance"]["status"], "warning")
        self.assertEqual(candidate["performance"]["counts"], {"passed":45, "warning":3})

    def test_device_claim_requires_matching_app_boot_and_install_gates(self):
        candidate = build_candidate()
        for mutate in (
            lambda value: value["installation"].update(installed_app_matches_candidate=False),
            lambda value: value["installation"].update(nvs_preserved=False),
            lambda value: value["installation"].update(install_boot_id="unknown"),
            lambda value: value["installation"].update(plan_id=""),
            lambda value: value["sources"].pop("readback_sha256"),
            lambda value: value["sources"].pop("sequence_sha256"),
            lambda value: value["recovery"].pop("backup_sha256"),
            lambda value: value["performance"].update(counts={"failed":1, "passed":47}),
            lambda value: value["performance"].update(counts={"pending":49, "passed":-1}),
            lambda value: value["motion"]["index"]["clips"].update(tried=""),
            lambda value: value["target"].update(flash_bytes=16 * 1024 * 1024),
            lambda value: value["build"].update(app_headroom_bytes=2000000),
        ):
            edited = deepcopy(candidate)
            mutate(edited)
            self.assertEqual(edited["status"], "installed-awaiting-validation")
            with self.assertRaises(ValueError):
                validate(edited)

    def test_cli_check_rejects_a_stale_saved_candidate(self):
        output = ROOT / "tmp" / "agent-development" / "release-stale-test.json"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("{}\n", encoding="utf-8")
        try:
            check = subprocess.run(
                [sys.executable, "-B", "scripts/release_candidate.py", "check", "--output", str(output)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertNotEqual(check.returncode, 0)
            self.assertIn("stale", check.stderr)
        finally:
            output.unlink(missing_ok=True)

    def test_invalid_shape_or_recovery_is_rejected(self):
        candidate = build_candidate()
        for key, value in (("canvas", 480), ("format", "EAF1"), ("semantics", 0)):
            edited = deepcopy(candidate)
            edited["shape"][key] = value
            with self.assertRaises(ValueError):
                validate(edited)
        edited = deepcopy(candidate)
        edited["installation"]["resource_partition_preserved"] = False
        with self.assertRaises(ValueError):
            validate(edited)
        edited = deepcopy(candidate)
        edited["motion"]["semantic_count"] = 28
        with self.assertRaises(ValueError):
            validate(edited)

    def test_cli_writes_and_checks_the_public_contract(self):
        output = ROOT / "tmp" / "agent-development" / "release-test.json"
        output.unlink(missing_ok=True)
        try:
            run = subprocess.run([sys.executable, "-B", "scripts/release_candidate.py", "build", "--output", str(output)],
                                 cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertTrue(output.is_file())
            self.assertEqual(json.loads(output.read_text(encoding="utf-8"))["schema"], "deskbot.release_candidate/v1")
            check = subprocess.run([sys.executable, "-B", "scripts/release_candidate.py", "check"],
                                   cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertIn('"valid": true', check.stdout)
        finally:
            output.unlink(missing_ok=True)
