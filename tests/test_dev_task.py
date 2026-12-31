"""Verify that offline checks can be handed off by run ID."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import build_recipes


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("deskbot_dev_task", ROOT / "scripts/dev-task.py")
task = importlib.util.module_from_spec(spec)
spec.loader.exec_module(task)


class DevTaskTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / "tmp"
        scratch.mkdir(exist_ok=True)
        folder = self.enterContext(tempfile.TemporaryDirectory(prefix="dev-task-test-", dir=scratch))
        self.enterContext(patch.object(task, "RUN_ROOT", Path(folder) / "task-runs"))

    def test_memo_plan_includes_recovery_without_creating_a_run(self):
        plan, module = task.plan("device-memo", "memo-capacity")
        self.assertEqual(plan["build_profile"], "body-n32r16")
        self.assertEqual(plan["scope"], "host")
        self.assertIn("重启", plan["scenario"]["expectations"][2])
        self.assertEqual([stage["id"] for stage in plan["stages"]], ["module-check", "browser-check"])
        self.assertIn("memo_store.cc", plan["sources"]["storage"])
        self.assertTrue((ROOT / module["browser_check"]).is_file())
        self.assertFalse(task.RUN_ROOT.exists())
        with self.assertRaisesRegex(ValueError, "unknown scenario"):
            task.plan("device-memo", "wrong-scenario")

    def test_browser_failure_can_be_retried_using_only_the_run_id(self):
        path, manifest = task.start("device-memo", "memo-capacity")
        run_id = manifest["run_id"]
        calls = []

        def run(module, log, *, browser_report=None):
            calls.append(browser_report is not None)
            if calls == [False, True]:
                log.write_text("ERROR: Chromium unavailable\n", encoding="utf-8")
                return 1
            log.write_text("OK\n", encoding="utf-8")
            if browser_report is not None:
                browser_report.write_text('{"result":"passed"}', encoding="utf-8")
            return 0

        with patch.object(task, "run_check", side_effect=run):
            self.assertEqual(task.check(path)[1], 0)
            resumed = task.show(task.manifest_path(run_id))
            self.assertEqual([s["state"] for s in resumed["stages"]], ["passed", "pending"])
            self.assertEqual(resumed["next_command"], f"python scripts/dev-task.py check {run_id}")
            self.assertEqual(task.check(task.manifest_path(run_id))[1], 1)
            failure = task.show(task.manifest_path(run_id))
            self.assertEqual(failure["stages"][1]["last_attempt"]["diagnostic"]["category"], "test")
            self.assertEqual(task.check(task.manifest_path(run_id))[1], 0)

        self.assertEqual(calls, [False, True, True])
        completed = task.show(task.manifest_path(run_id))
        self.assertEqual(completed["result"], "passed")
        self.assertIsNone(completed["next_command"])
        attempts = task.load_manifest(path)["stages"][1]["attempts"]
        self.assertEqual([item["state"] for item in attempts], ["failed", "passed"])
        self.assertNotEqual(attempts[0]["log"], attempts[1]["log"])
        self.assertTrue((ROOT / attempts[1]["report"]).is_file())

    def test_batch_stops_on_failure_and_resumes_without_rerunning_completed_checks(self):
        path, _ = task.start("device-memo", "memo-capacity")
        calls = []

        def run(module, log, *, browser_report=None):
            calls.append("browser" if browser_report else "host")
            log.write_text("test output", encoding="utf-8")
            if len(calls) == 1:
                return 17
            if browser_report:
                browser_report.write_text('{"result":"passed"}', encoding="utf-8")
            return 0

        with patch.object(task, "run_check", side_effect=run):
            failed, code = task.check(path, batch=True)
            self.assertEqual((failed["next_stage"], code, calls), ("module-check", 17, ["host"]))
            completed, code = task.check(path, batch=True)
            self.assertEqual((completed["result"], completed["next_stage"], code), ("passed", None, 0))
            self.assertEqual(task.check(path, batch=True)[1], 0)
        self.assertEqual(calls, ["host", "host", "browser"])
        self.assertEqual([s["attempt_count"] for s in completed["stages"]], [2, 1])

    def test_batch_excludes_device_work_even_if_the_manifest_has_mixed_stages(self):
        path, manifest = task.start("device-memo", "memo-capacity")
        with patch.object(task, "run_check") as run, patch.object(task, "task_build") as build:
            for change in ({"scope": "device"}, {"device": {}}, {"device": {"port": "COM4"}},
                           {"stages": manifest["stages"] + [{"id": "device-install", "state": "pending"}]}):
                task.write_json(path, {**manifest, **change})
                before = path.read_bytes()
                with self.assertRaises(ValueError):
                    task.check(path, batch=True)
                self.assertEqual(path.read_bytes(), before)
            run.assert_not_called()
            build.assert_not_called()

    def test_batch_catches_an_input_change_between_stages(self):
        path, _ = task.start("device-memo", "memo-capacity")
        original = task.replan
        calls = []

        def replan(manifest):
            plan, module = original(manifest)
            calls.append(True)
            if len(calls) == 3:
                plan["input_digest"] = "another editor saved a file"
            return plan, module

        with patch.object(task, "replan", side_effect=replan), patch.object(task, "run_check", return_value=0) as run:
            with self.assertRaisesRegex(ValueError, "registered inputs changed"):
                task.check(path, batch=True)
        self.assertEqual(run.call_count, 1)
        self.assertEqual([s["state"] for s in task.load_manifest(path)["stages"]], ["passed", "pending"])

    def test_registered_input_change_blocks_execution_and_keeps_old_record(self):
        path, manifest = task.start("device-memo", "memo-capacity")
        original = task.plan

        def changed_plan(module_id, scenario_id):
            plan, module = original(module_id, scenario_id)
            plan["input_digest"] = "changed"
            return plan, module

        with patch.object(task, "plan", side_effect=changed_plan):
            self.assertEqual(task.show(path)["result"], "stale")
            with self.assertRaisesRegex(ValueError, "registered inputs changed"):
                task.check(path)
        self.assertEqual(task.load_manifest(path), manifest)

    def test_resume_uses_selected_scenario_and_executable_inputs_only(self):
        fixture = task.RUN_ROOT.parent / "test.py"
        fixture.write_text("original", encoding="utf-8")
        preview = fixture.with_name("preview.js")
        preview.write_text("original", encoding="utf-8")
        module = {
            "id": "sample", "name": "sample", "build_profile": "host",
            "sources": {}, "interfaces": {}, "check": [task.repository_path(fixture)],
            "history": {"guide": "docs/old.md"},
            "preview": {"design_reference": "docs/old.html", "interactions": task.repository_path(preview)},
            "scenarios": {"selected": {"expectations": ["original"]}, "other": {}},
        }
        with patch.object(task, "load_modules", return_value={"sample": module}):
            path, _ = task.start("sample", "selected")
            module["history"] = {"guide": "docs/new.md"}
            module["name"] = "New name"
            module["preview"]["design_reference"] = "docs/new.html"
            module["scenarios"]["other"]["title"] = "unrelated"
            self.assertEqual(task.show(path)["result"], "pending")
            preview.write_text("modified", encoding="utf-8")
            self.assertEqual(task.show(path)["result"], "stale")
            preview.write_text("original", encoding="utf-8")
            module["scenarios"]["selected"]["expectations"] = ["updated"]
            self.assertEqual(task.show(path)["result"], "stale")
            module["scenarios"]["selected"]["expectations"] = ["original"]
            self.assertEqual(task.show(path)["result"], "pending")
            fixture.write_text("changed", encoding="utf-8")
            self.assertEqual(task.show(path)["result"], "stale")

    def test_interrupted_attempt_is_retained(self):
        path, _ = task.start("device-memo", "memo-capacity")
        with patch.object(task, "run_check", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                task.check(path)

        def complete(module, log, *, browser_report=None):
            log.write_text("OK\n", encoding="utf-8")
            return 0

        with patch.object(task, "run_check", side_effect=complete):
            task.check(path)
        attempts = task.load_manifest(path)["stages"][0]["attempts"]
        self.assertEqual([item["state"] for item in attempts], ["interrupted", "passed"])

    def test_active_run_rejects_a_second_writer(self):
        path, _ = task.start("device-memo", "memo-capacity")
        with task.claim_run(path):
            with self.assertRaisesRegex(ValueError, "already running"):
                task.check(path)

    def test_id_cannot_be_a_relative_path(self):
        with self.assertRaisesRegex(ValueError, "expected a task run ID"):
            task.manifest_path("../task-ab123456")

    def test_recipe_appends_build_stages_and_tracks_other_firmware_inputs(self):
        with patch.object(task, "task_build_inputs", return_value={"other-module.cc": "before"}):
            path, manifest = task.start("device-memo", "memo-capacity", "offline-ci")
            self.assertEqual(manifest["scope"], "firmware")
            self.assertEqual([stage["id"] for stage in manifest["stages"]],
                             ["module-check", "browser-check", "doctor", "build", "artifact-check"])
            self.assertNotIn("token", json.dumps(manifest))
            self.assertEqual(task.show(path)["result"], "pending")
        with patch.object(task, "task_build_inputs", return_value={"other-module.cc": "after"}):
            stale = task.show(path)
            self.assertEqual(stale["result"], "stale")
            self.assertIn("--recipe offline-ci", stale["next_command"])
        with self.assertRaisesRegex(ValueError, "requires --wifi-profile"):
            task.plan("device-memo", recipe_id="daily")
        with self.assertRaisesRegex(ValueError, "generates its own pairing"):
            task.plan("device-memo", recipe_id="offline-ci", wifi_profile=Path("tmp/a"))

    def test_firmware_interpreter_uses_preflight_and_current_environment(self):
        interpreter = task.sys.executable
        with patch.object(build_recipes, "os") as system, patch.object(task.subprocess, "check_output") as probe:
            system.name = "nt"
            system.environ = {}
            probe.return_value = "  " + interpreter + "\r\n"
            self.assertEqual(task.firmware_python(), interpreter)
            command = probe.call_args.args[0]
            self.assertEqual(command[-2:], ["-Mode", "IdfPython"])
            self.assertEqual(command[-3], str(ROOT / "scripts/preflight-deskbot-toolchain.ps1"))
            probe.return_value = str(task.RUN_ROOT / "missing-python.exe")
            with self.assertRaisesRegex(ValueError, "could not locate ESP-IDF Python"):
                task.firmware_python()

            probe.reset_mock()
            system.environ = {"IDF_PYTHON_ENV_PATH": task.sys.prefix}
            self.assertEqual(task.firmware_python(), interpreter)
            probe.assert_not_called()
            system.name = "posix"
            system.environ = {}
            self.assertEqual(task.firmware_python(), interpreter)
            probe.assert_not_called()

    def completed_face_checks(self, path, manifest):
        self.assertEqual([s["id"] for s in manifest["stages"]],
                         ["module-check", "browser-check", "doctor", "build", "artifact-check"])
        for stage in manifest["stages"][:2]:
            stage["state"] = "passed"
        task.write_json(path, manifest)

    def test_failed_firmware_interpreter_lookup_keeps_a_retryable_attempt(self):
        self.enterContext(patch.object(task, "task_build_inputs", return_value={}))
        path, manifest = task.start("realtime-face", None, "offline-ci")
        self.completed_face_checks(path, manifest)
        self.enterContext(patch.object(task, "WORK", path.parent))
        error = task.subprocess.CalledProcessError(1, ["powershell.exe"], stderr="Missing ESP-IDF Python")
        with (patch.object(task, "firmware_python", side_effect=error),
              patch.object(task.subprocess, "run") as execute):
            failed, code = task.check(path, batch=True)
            self.assertEqual((code, failed["next_stage"]), (1, "doctor"))
            doctor = next(s for s in failed["stages"] if s["id"] == "doctor")
            self.assertEqual(doctor["last_attempt"]["state"], "failed")
            self.assertIn("Missing ESP-IDF Python", (ROOT / doctor["last_attempt"]["log"]).read_text())
            execute.assert_not_called()

    def test_batch_completes_a_firmware_task_through_verified_artifacts(self):
        self.enterContext(patch.object(task, "task_build_inputs", return_value={}))
        path, _ = task.start("realtime-face", None, "offline-ci")
        self.enterContext(patch.object(task, "WORK", path.parent))
        calls = []

        def firmware_stage(path, manifest, stage, attempt, log):
            calls.append(stage["id"])
            log.write_text("verified", encoding="utf-8")
            return 0

        def artifacts(manifest, log, report):
            calls.append("artifact-check")
            log.write_text("verified", encoding="utf-8")
            report.write_text('{"result":"passed"}', encoding="utf-8")
            return 0

        def face_stage(module, log, *, browser_report):
            calls.append("browser-check" if browser_report else "module-check")
            if browser_report:
                task.write_json(browser_report, {"result": "passed"})
            return 0

        with (patch.object(task, "run_check", side_effect=face_stage),
              patch.object(task, "run_firmware_stage", side_effect=firmware_stage),
              patch.object(task, "check_task_artifacts", side_effect=artifacts)):
            result, code = task.check(path, batch=True)
        self.assertEqual((result["result"], code, result["next_stage"]), ("passed", 0, None))
        self.assertEqual(calls, ["module-check", "browser-check", "doctor", "build", "artifact-check"])
        self.assertTrue(all(stage["attempt_count"] == 1 for stage in result["stages"]))

    def test_build_failure_resumes_with_an_exact_report_and_native_diagnostic(self):
        work = task.RUN_ROOT.parent
        self.enterContext(patch.object(task, "WORK", work))
        self.enterContext(patch.object(task, "task_build_inputs", return_value={}))
        path, manifest = task.start("realtime-face", None, "offline-ci")
        self.completed_face_checks(path, manifest)
        calls = []

        def invoke(command, *, cwd, stdout, stderr):
            self.assertEqual(command[0], "idf-python")
            action = command[3]
            build_id = command[command.index("--run-id") + 1]
            report = work / "build-runs" / build_id / "report.json"
            calls.append(action)
            code = 37 if calls == ["doctor", "build"] else 0
            diagnostic = {"category": "compiler", "line": 1, "start": 1,
                          "lines": ["src.cc:1:1: error: stopped"]} if code else None
            task.write_json(report, {
                "run": build_id, "action": action, "recipe": manifest["recipe"],
                "task_run_id": manifest["run_id"], "exit_code": code, "diagnostic": diagnostic,
            })
            stdout.write(b"builder summary\n")
            return type("Result", (), {"returncode": code})()

        with (patch.object(task, "firmware_python", return_value="idf-python"),
              patch.object(task.subprocess, "run", side_effect=invoke)):
            self.assertEqual(task.check(path)[1], 0)
            self.assertEqual(task.check(path)[1], 37)
            failed = next(s for s in task.show(path)["stages"] if s["id"] == "build")["last_attempt"]
            self.assertEqual(failed["diagnostic"]["category"], "compiler")
            self.assertEqual(task.check(path)[1], 0)
        built = next(s for s in task.load_manifest(path)["stages"] if s["id"] == "build")["attempts"]
        self.assertNotEqual(built[0]["build_run"], built[1]["build_run"])
        with patch.object(task, "verify_build_report", return_value={"result": "passed"}) as verify:
            self.assertEqual(task.check(path)[1], 0)
            self.assertEqual(verify.call_args.args[0], work / "build-runs" / built[-1]["build_run"] / "report.json")
        self.assertEqual(task.show(path)["result"], "passed")

    def test_modified_build_report_is_rejected_before_artifact_check(self):
        self.enterContext(patch.object(task, "task_build_inputs", return_value={}))
        path, manifest = task.start("realtime-face", None, "offline-ci")
        self.enterContext(patch.object(task, "WORK", path.parent.parent))
        receipt = task.WORK / "build-runs/build-ab123456/report.json"
        receipt.parent.mkdir(parents=True)
        receipt.write_text("{}", encoding="utf-8")
        for stage in manifest["stages"][:-1]:
            stage["state"] = "passed"
        manifest["stages"][-2]["attempts"] = [{
            "build_run": "build-ab123456", "build_report": task.repository_path(receipt),
            "build_report_sha256": "changed",
        }]
        task.write_json(path, manifest)
        with patch.object(task, "verify_build_report") as verify:
            self.assertEqual(task.check(path)[1], 1)
            verify.assert_not_called()
