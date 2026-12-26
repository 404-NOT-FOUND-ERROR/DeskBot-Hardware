"""Exercise task device continuation against the production App transaction."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from protocol import studio_app_deployment as tx
from scripts import dev_task_device as device
from tests.test_dev_task import task
from tests import test_wifi_trial_deployment as wifi_fixture


ROOT = Path(__file__).resolve().parents[1]


class DeviceContinuationTests(unittest.TestCase):
    def setUp(self):
        self.live = wifi_fixture.WifiDeploymentTests("test_install_changes_only_app_and_verifies_worker")
        self.live.setUp()
        self.addCleanup(self.live.doCleanups)
        self.folder = self.live.folder
        self.pins = self.live.pins
        (self.folder / "wifi-pins.json").write_bytes(tx.canonical(self.pins))
        self.manifest = {
            "run_id": "task-ab123456", "device": {
                "port": "COM4", "device_id": self.live.runner.hello["device_id"] if "device_id" in self.live.runner.hello else "device-" + "a" * 32,
                "identity_sha256": self.pins["identity_sha256"],
                "candidate_app_elf_sha256": self.pins["app_elf_sha256"],
                "candidate_build_report_sha256": self.pins["build_report_sha256"],
                "live_run": self.folder.relative_to(ROOT).as_posix(),
                "manual_acceptance": {"screen": "pending", "three_round_voice": "pending"},
            },
        }
        self.log = self.folder / "checks.log"
        self.publish = Mock()

    def commit(self):
        result = tx.install(self.live.plan, self.live.device, tx.Journal(self.folder, self.live.plan))
        (self.folder / "install-result.json").write_bytes(tx.canonical(result))
        self.manifest["device"]["device_id"] = result["boot"]["hello"]["device_id"]
        self.manifest["device"]["observed_boot_id"] = result["boot"]["hello"]["boot_id"]
        return result

    def test_committed_install_is_resumed_without_rewriting_the_device(self):
        result = self.commit()
        self.assertEqual(len(self.live.runner.writes), 1)
        (self.folder / "install-result.json").unlink()
        with patch.object(device, "invoke", side_effect=AssertionError("repeated installation")):
            resumed = device.install(self.manifest, self.log, self.publish)
        self.assertEqual(resumed["result"], "passed")
        self.assertEqual(resumed["hello"], result["boot"]["hello"])
        self.assertEqual(len(self.live.runner.writes), 1)
        self.assertTrue((self.folder / "install-result.json").is_file())

    def test_installation_record_rejects_modified_readback_and_other_candidate(self):
        result = self.commit()
        for key, value in (("app_bytes", 1), ("verified_ranges", [])):
            changed = deepcopy(result)
            changed["readback"][key] = value
            (self.folder / "install-result.json").write_bytes(tx.canonical(changed))
            journal = tx.Journal(self.folder, self.live.plan)
            journal.save("installed", readback=changed["readback"], boot=changed["boot"])
            with self.assertRaisesRegex(ValueError, "evidence differs"):
                device.installed_record(self.manifest["device"])

    def test_interrupted_write_recovers_before_a_fresh_preflight(self):
        tx.Journal(self.folder, self.live.plan).save("restore_required")
        self.live.runner.data[tx.START:tx.START + 32] = b"\0" * 32
        fresh = self.folder.parent / ("e3c-live-20261220-wifi-" + self.folder.name[-5:] + "-fresh")
        self.manifest["device"]["plan_run"] = "tmp/offline-plan"
        self.manifest["device"]["baseline_app_elf_sha256"] = "a" * 64
        self.manifest["device"]["usb_key"] = "b" * 64
        phases = []

        def invoke(arguments, log):
            phases.append(arguments[0])
            if arguments[0] == "recover":
                tx.recover(self.live.plan, self.live.device, tx.Journal(self.folder, self.live.plan))
            elif arguments[0] == "prepare-live":
                raise ValueError("stop at the next preflight")

        with (patch.object(device, "invoke", side_effect=invoke),
              patch.object(device, "allocate", return_value=fresh),
              patch.object(device, "capture_identity", return_value={"usb_key": "b" * 64})):
            with self.assertRaisesRegex(ValueError, "next preflight"):
                device.install(self.manifest, self.log, self.publish)
        self.assertEqual(phases, ["recover", "prepare-live"])
        self.assertEqual(bytes(self.live.runner.data), self.live.plan.snapshot)
        self.assertEqual(self.manifest["device"]["recovery"]["result"], "passed")
        self.assertEqual(self.manifest["device"]["live_run"], device.relative(self.folder))
        self.assertEqual(self.manifest["device"]["recovery"]["run"], self.manifest["device"]["live_run"])

    def test_restore_preserves_new_notes_and_publication_rechecks_journal_without_rewriting(self):
        from scripts import release_candidate as releases
        self.commit()
        d = self.manifest["device"]
        device.installed_result(d, self.publish)
        d.update(rollback_edition=self.pins["rollback_edition"],
                 baseline_app_elf_sha256=device.app_elf(self.live.plan.rollback[:self.pins["original_bytes"]]))
        self.live.runner.data[0x9000:0x9004] = b"note"
        journal = tx.Journal(self.folder, self.live.plan)
        tx.recover(self.live.plan, self.live.device, journal)
        writes = list(self.live.runner.writes)
        self.assertEqual(bytes(self.live.runner.data[0x9000:0x9004]), b"note")
        with patch.object(device, "invoke", side_effect=AssertionError("unexpected device call")):
            receipt = device.restore(self.manifest, self.log)
        self.assertTrue(receipt["runtime_nvs_preserved"])
        self.assertNotEqual(receipt["boot_id"], d["installation"]["boot_id"])
        candidate = releases.load_json(ROOT / "docs/esp-design/release-offline-20261224.json")
        candidate["build"].update(recipe="diagnostic", app_sha256=self.pins["candidate_sha256"],
                                  app_elf_sha256=self.pins["app_elf_sha256"])
        candidate["sources"]["package_report_sha256"] = self.pins["build_report_sha256"]
        candidate["shape"]["image_sha256"] = tx.sha(self.live.plan.snapshot[0x1000000:0x1800000])
        report = self.folder / "recovery.json"
        report.write_bytes(tx.canonical(receipt))
        d["recovery"] = receipt | dict(report=device.relative(report), report_sha256=device.digest(report))
        releases.recovery_snapshot(d, candidate)
        self.assertEqual(releases.validate(candidate)["status"], "restored")
        self.assertIsNone(candidate["installation"])
        self.assertNotIn("device_id", json.dumps(candidate))
        report.write_text("{}")
        with self.assertRaisesRegex(ValueError, "恢复回执"):
            releases.recovery_snapshot(d, candidate)
        state = journal.load()
        for stale in (d | {"installation": d["installation"] | {"plan_id": "f" * 64}},
                      d | {"observed_boot_id": receipt["boot_id"]}):
            with self.assertRaisesRegex(ValueError, "readback"):
                device.restored_record(stale, self.live.plan, state)
        for key in ("runtime_nvs_preserved", "static_outside_app_equal", "app_byte_equal"):
            altered = deepcopy(state)
            altered["readback"][key] = False
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "readback"):
                device.restored_record(d, self.live.plan, altered)
        self.assertEqual(writes,self.live.runner.writes)

    def test_diagnostic_regression_failure_keeps_the_committed_install(self):
        self.commit()
        connection = self.folder / "device-regression"
        connection.mkdir()
        report = connection / "regression.json"
        report.write_text(json.dumps({"result": "failed", "boot_id": self.manifest["device"]["observed_boot_id"]}))
        adapter = Mock()
        adapter.verify_display.return_value = {"result": "failed", "report": str(report)}
        with (patch.object(device, "deployment_module", return_value=adapter),
              patch.object(device.ReviewedTrial, "check_build_evidence", return_value={})):
            with self.assertRaisesRegex(ValueError, "regression is incomplete"):
                device.step(self.manifest, {"display_lab": True}, "device-regression", connection,
                            self.log, self.publish)
        self.assertEqual(tx.Journal(self.folder, self.live.plan).load()["phase"], "installed")
        self.assertEqual(len(self.live.runner.writes), 1)

    def test_local_owner_is_released_after_an_observation_error(self):
        self.manifest["device"]["workbench"] = "http://127.0.0.1:8779"
        self.manifest["device"].pop("live_run")
        calls = []

        def request(owner, path, value):
            calls.append(value["action"])
            return {"result": "acquired" if value["action"] == "acquire" else "released"}

        with patch("protocol.studio_shared_owner.SharedWorkbenchBridge.request", request):
            with self.assertRaisesRegex(ValueError, "disconnected"):
                with device.port_access(self.manifest, self.publish):
                    raise ValueError("USB disconnected")
        self.assertEqual(calls, ["acquire", "release"])
        self.assertEqual(self.manifest["device"]["usb_lease"]["state"], "released")


class TaskDeviceIntegrationTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory(dir=ROOT / "tmp", prefix="task-device-"))
        self.enterContext(patch.object(task, "RUN_ROOT", Path(folder) / "tasks"))
        self.enterContext(patch.object(task, "WORK", Path(folder)))

    def test_attached_build_continues_even_when_the_working_source_has_changed(self):
        path, manifest = task.start("device-memo", "memo-capacity")
        for stage in manifest["stages"]:
            stage["state"] = "passed"
        manifest["device"] = {"port": "COM4"}
        manifest["stages"].append({"id": "device-preflight", "state": "pending", "attempts": []})
        task.write_json(path, manifest)
        with (patch.object(task, "task_build", return_value=(None, {}, {})),
              patch.object(task, "replan", side_effect=AssertionError("mutable sources")),
              patch.object(device, "step", return_value={"result": "passed"}),
              patch.object(device, "port_access") as access):
            self.assertEqual(task.check(path)[1], 0)
            self.assertEqual(task.show(path)["result"], "passed")
            access.assert_called_once()

    def test_recovery_works_when_candidate_build_is_unavailable(self):
        path, manifest = task.start("device-memo", "memo-capacity")
        manifest["device"] = {"live_run": "tmp/test"}
        task.write_json(path, manifest)
        with (patch.object(task, "task_build", side_effect=AssertionError("build required")),
              patch.object(device, "restore", return_value={"result": "passed"}),
              patch.object(device, "port_access")):
            result = task.recover_device(path)
        self.assertEqual(result["result"], "restored")
        self.assertIsNone(result["next_command"])
        self.assertIsNone(result["next_stage"])
        self.assertIsNone(result["recovery_command"])

    def test_interrupted_recovery_retains_task_and_excludes_old_acceptance(self):
        path, manifest = task.start("device-memo", "memo-capacity")
        manifest["device"] = {"live_run": "tmp/test", "automatic_result":"passed",
                              "manual_acceptance":{"screen":"passed","three_round_voice":"passed"}}
        task.write_json(path,manifest)
        with (patch.object(device,"restore",side_effect=ValueError("fixture disconnect")),
              patch.object(device,"port_access"), self.assertRaisesRegex(ValueError,"disconnect")):
            task.recover_device(path)
        r = task.view(path, task.load_manifest(path))
        self.assertEqual((r["result"],r["acceptance"]),("recovery-pending","pending"))
        self.assertEqual(r["next_command"],"python scripts/dev-task.py recover " + manifest["run_id"])
        with self.assertRaisesRegex(ValueError,"interrupted recovery"):
            task.check(path)

    def test_incomplete_evidence_never_counts_as_accepted(self):
        path, manifest = task.start("device-memo", "memo-capacity")
        for stage in manifest["stages"]:
            stage["state"] = "passed"
        manifest["scope"] = "device"
        device = {
            "observed_boot_id": "boot-" + "a" * 32, "automatic_result": "passed",
            "manual_acceptance": {"screen": "passed", "three_round_voice": "passed"},
        }
        cases = [{}, {**device, "automatic_result": None}, {**device, "observed_boot_id": ""}]
        for manual in (None, {}, {"screen": "passed"}, {"three_round_voice": "passed"}):
            cases.append({**device, "manual_acceptance": manual})
        for partial in cases:
            with self.subTest(partial=partial):
                report = task.view(path, {**manifest, "device": partial})
                self.assertEqual(report["acceptance"], "pending")
        manifest["device"] = {**device, "manual_acceptance": {"screen": "failed"}}
        self.assertEqual(task.view(path, manifest)["acceptance"], "failed")
        manifest["device"] = {**device, "observed_boot_id": ""}
        task.write_json(path, manifest)
        with patch.object(task, "task_build"), self.assertRaisesRegex(ValueError, "observed boot"):
            task.record_acceptance(path, screen_status="passed", voice_status="passed", boot_id="")

    def test_manual_acceptance_is_bound_to_completed_candidate_and_observed_boot(self):
        path, manifest = task.start("device-memo", "memo-capacity")
        for stage in manifest["stages"]:
            stage["state"] = "passed"
        boot_id = "boot-" + "a" * 32
        manifest["device"] = {
            "observed_boot_id": boot_id, "automatic_result": "passed",
            "manual_acceptance": {"screen": "pending", "three_round_voice": "pending"},
        }
        task.write_json(path, manifest)
        with patch.object(task, "task_build"):
            self.assertEqual(task.show(path)["acceptance"], "pending")
            with self.assertRaisesRegex(ValueError, "observed boot"):
                task.record_acceptance(path, screen_status="passed", voice_status="passed", boot_id="other")
            report = task.record_acceptance(path, screen_status="passed", voice_status="passed", boot_id=boot_id)
            self.assertEqual(report["acceptance"], "passed")


if __name__ == "__main__":
    unittest.main()
