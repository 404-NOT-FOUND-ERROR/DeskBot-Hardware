"""Exercise resumable diagnostic tasks without a serial port or a firmware build."""

import json
from pathlib import Path
import shutil
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts import dev_task_device as device, dev_task_verify as verify
from scripts.build_recipes import digest
from tests import test_display_menu_performance as fixture
from tests.test_dev_task import task


class VerificationTests(unittest.TestCase):
    def setUp(self):
        scratch = task.ROOT / "tmp"
        scratch.mkdir(exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=scratch)))
        self.enterContext(patch.object(task, "WORK", self.root))
        self.enterContext(patch.object(task, "RUN_ROOT", self.root / "tasks"))
        f = fixture.DisplayMenuPerformanceTests()
        f.setUp()
        self.addCleanup(f.doCleanups)
        f.run = self.root
        live = self.root / "live"
        self.base, self.old_voice = f.tools("before")
        tools, voice = f.tools("after")
        self.basic = live / "display-regression/run-basic/report.json"
        self.tools = live / "display-regression/run-tools/report.json"
        self.basic.parent.mkdir(parents=True)
        shutil.copytree(f.display_dir, self.basic.parent, dirs_exist_ok=True)
        tools.parent.rename(self.tools.parent)
        self.voice = self.tools.parent / voice.name
        for path in self.basic.parent.rglob("report.json"):
            data = json.loads(path.read_bytes())
            data.update(boot_id="boot-after")
            if "steps" in data:
                data["plan_id"] = "after"
                for step in data["steps"]:
                    step["boot_id"] = "boot-after"
            task.write_json(path, data)
        for path in (self.voice, self.old_voice):
            data = json.loads(path.read_bytes())
            data["touch"] = None
            task.write_json(path, data)
        self.path, m = task.start("device-memo", "memo-capacity")
        m["scope"] = "device"
        m["stages"].extend(dict(id=k, attempts=[]) for k in device.STAGES)
        for stage in m["stages"]:
            stage["state"] = "passed"
        m["device"] = dict(port="COM4", device_id="device-test", usb_key="same-usb",
                           observed_boot_id="boot-after", candidate_app_elf_sha256="a" * 64,
                           installation=dict(plan_id="after", readback={}, boot_id="boot-after"),
                           regression_report=device.relative(self.basic), regression_report_sha256=digest(self.basic),
                           automatic_result="passed", live_run=device.relative(live),
                           manual_acceptance=dict(screen="pending", three_round_voice="pending"))
        task.write_json(self.path, m)
        self.enterContext(patch.object(task, "task_build", return_value=(None, {"display_lab": True}, {})))
        self.enterContext(patch.object(device, "installed_record", return_value=(
            live, SimpleNamespace(id="after"), dict(readback={}, boot=dict(hello=dict(boot_id="boot-after"))))))
        self.enterContext(patch.object(device, "install", side_effect=AssertionError("unexpected write")))
        self.args = dict(baseline_report=self.base, baseline_observations=[self.old_voice])

    def test_resume_partial_audio_across_processes_and_manual_result(self):
        with patch.object(device, "port_access", side_effect=AssertionError("offline opened USB")):
            initial = task.verify_device(self.path, **self.args)
            self.assertEqual((initial["next"], initial["replies"]), ("voice", 0))
            self.assertEqual(task.verify_device(self.path), initial)
            self.assertIn("--listen", task.show(self.path)["next_command"])
            sample = json.loads(self.voice.read_bytes())
            for i in range(3):
                piece = self.root / f"reply-{i}.json"
                task.write_json(piece, dict(sample, reply_audio=sample["reply_audio"][i:i + 1]))
                record = task.verify_device(self.path, observations=[piece])
                self.assertEqual(record["replies"], i + 1)
                self.assertEqual(record, task.verify_device(self.path, observations=[piece]))
            self.assertEqual(record["budget"]["status"], "passed")
            self.assertEqual(task.show(self.path)["acceptance"], "pending")
            self.assertEqual(task.record_acceptance(self.path, screen_status="passed", voice_status="passed",
                                                    boot_id="boot-after")["acceptance"], "passed")
            self.assertTrue((task.ROOT / initial["comparison"]).is_file())

    def test_mismatched_evidence_does_not_replace_a_checkpoint(self):
        record = task.verify_device(self.path, observations=[self.voice], **self.args)
        data = json.loads(self.voice.read_bytes())
        other = self.root / "foreign.json"
        saved = self.path.read_bytes()
        for key, value in (("boot_id", "other"), ("device_id", "other"), ("port", "COM1"),
                           ("app_elf_sha256", "b" * 64), ("touch", {"action": "home-tap"})):
            task.write_json(other, {**data, key: value, "reply_audio": []})
            with self.assertRaises(ValueError):
                task.verify_device(self.path, observations=[other])
        shutil.copyfile(self.voice, other)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            task.verify_device(self.path, observations=[other])
        self.assertEqual(self.path.read_bytes(), saved)
        self.assertEqual(record, task.verify_device(self.path))

    def test_changed_child_report_marks_show_stale_and_blocks_acceptance(self):
        task.verify_device(self.path, **self.args)
        step = self.tools.parent / "menu-open/report.json"
        step.write_bytes(step.read_bytes() + b" ")
        self.assertEqual(task.show(self.path)["result"], "stale")
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            task.record_acceptance(self.path, screen_status="passed", voice_status="passed", boot_id="boot-after")

    def test_invalid_plan_does_not_attach_and_incomplete_tools_need_live(self):
        data = json.loads(self.tools.read_bytes())
        task.write_json(self.tools, {**data, "plan_id": "other"})
        with self.assertRaisesRegex(ValueError, "plan"):
            task.verify_device(self.path, display_report=self.tools)
        task.write_json(self.tools, {**data, "result": "in_progress"})
        self.assertEqual(task.verify_device(self.path, **self.args)["next"], "tools")
        self.assertTrue(task.show(self.path)["next_command"].endswith("--live"))
        with self.assertRaises(ValueError):
            task.verify_device(self.path, listen=60)

    def test_retry_after_usb_failure_reuses_tools_and_preserves_feedback(self):
        record = task.verify_device(self.path, **self.args)
        with (patch.object(device, "capture_identity", return_value=dict(
                usb_key="same-usb", hello=dict(boot_id="boot-after"))),
              patch.object(verify, "run_tools", side_effect=AssertionError("repeated tools")),
              patch.object(verify, "listen", side_effect=[OSError("disconnected"), self.voice])):
            with self.assertRaises(OSError):
                task.verify_device(self.path, live=True, listen=30)
            self.assertEqual(task.verify_device(self.path), record)
            self.assertEqual(task.verify_device(self.path, live=True, listen=30)["next"], "feedback")

    def test_reboot_archives_previous_boot_and_only_restarts_post_install(self):
        record = task.verify_device(self.path, observations=[self.voice], **self.args)
        task.record_acceptance(self.path, screen_status="passed", voice_status="passed", boot_id="boot-after")
        with (patch.object(device, "capture_identity", return_value=dict(
                usb_key="same-usb", hello=dict(boot_id="boot-new"))),
              patch.object(task, "_check_stage", side_effect=OSError("interrupted after checkpoint"))):
            with self.assertRaises(OSError):
                task.verify_device(self.path, live=True)
        view = task.show(self.path)
        self.assertEqual((view["acceptance"], view["next_stage"]), ("pending", "device-reconnect"))
        d = view["device"]
        self.assertNotIn("verification", d)
        self.assertEqual(d["previous_checks"][-1]["verification"]["report"], record["report"])
        self.assertEqual(d["manual_acceptance"]["screen"], "pending")
        self.assertEqual([s["id"] for s in view["stages"] if s["state"] == "pending"],
                         ["device-reconnect", "device-regression"])

    def test_wrong_usb_and_non_diagnostic_build_do_not_start_live_checks(self):
        with patch.object(device, "capture_identity", return_value=dict(usb_key="other")):
            with self.assertRaisesRegex(ValueError, "USB"):
                task.verify_device(self.path, live=True)
        with patch.object(task, "task_build", return_value=(None, {"display_lab": False}, {})):
            with self.assertRaisesRegex(ValueError, "diagnostic"):
                task.verify_device(self.path, live=True)

    def test_changed_policy_recomputes_from_saved_samples_without_usb(self):
        first = task.verify_device(self.path, observations=[self.voice], **self.args)
        changed = self.root / "new-policy.json"
        changed.write_bytes(verify.LIMITS.read_bytes() + b"\n")
        with (patch.object(verify, "LIMITS", changed), patch("scripts.performance_budget.LIMITS", changed),
              patch.object(device, "port_access", side_effect=AssertionError("offline opened USB"))):
            self.assertEqual(task.show(self.path)["result"], "stale")
            fresh = task.verify_device(self.path)
            self.assertEqual(fresh["files"], first["files"])
            self.assertNotEqual(fresh["report"], first["report"])
            self.assertEqual(task.show(self.path)["result"], "passed")
            self.assertEqual(task.load_manifest(self.path)["device"]["verification_history"], [first["report"]])

    def test_reboot_between_retries_reconnects_before_any_touch(self):
        m = task.load_manifest(self.path)
        m["stages"][-1]["state"] = "failed"
        task.write_json(self.path, m)
        with (patch.object(device, "capture_identity", return_value=dict(
                usb_key="same-usb", hello=dict(boot_id="boot-new"))),
              patch.object(task, "_check_stage", side_effect=OSError("paused"))):
            with self.assertRaisesRegex(OSError, "paused"):
                task.verify_device(self.path, live=True)
        self.assertEqual(task.show(self.path)["next_stage"], "device-reconnect")

    def test_changed_comparison_or_forged_step_does_not_become_a_voice_result(self):
        record = task.verify_device(self.path, **self.args)
        data = json.loads(self.voice.read_bytes())
        data["reply_audio"][0]["step"] = "timer-test"
        task.write_json(self.voice, data)
        with self.assertRaisesRegex(ValueError, "invalid reply"):
            task.verify_device(self.path, observations=[self.voice])
        (task.ROOT / record["comparison"]).write_text("{}")
        self.assertEqual(task.show(self.path)["result"], "stale")
        with self.assertRaisesRegex(ValueError, "evidence changed"):
            task.verify_device(self.path)

    def test_interrupted_rerun_requires_fresh_tools_and_retains_same_boot_replies(self):
        previous = task.verify_device(self.path, observations=[self.voice], **self.args)
        fresh = self.tools.parent.with_name("run-retry") / "report.json"
        with (patch.object(device, "capture_identity", return_value=dict(
                usb_key="same-usb", hello=dict(boot_id="boot-after"))),
              patch.object(verify, "run_tools", side_effect=[OSError("lost USB"), fresh]) as run):
            with self.assertRaisesRegex(OSError, "lost USB"):
                task.verify_device(self.path, live=True, rerun_tools=True)
            self.assertEqual(task.show(self.path)["verification_next"], "tools")
            pending = task.verify_device(self.path)
            self.assertEqual((pending["tools"], pending["budget"], pending["replies"]), (None, None, 3))
            self.assertEqual(pending["observations"], previous["observations"])
            self.assertTrue((task.ROOT / previous["comparison"]).is_file())
            shutil.copytree(self.tools.parent, fresh.parent)
            current = task.verify_device(self.path, live=True)
            self.assertEqual(run.call_count, 2)
        self.assertEqual(current["tools"], device.relative(fresh))
        self.assertEqual((current["next"], current["replies"]), ("feedback", 3))
        self.assertEqual(current, task.verify_device(self.path))

    def change_state(self, step, state):
        path = self.tools.parent / step / "report.json"
        sample = json.loads(path.read_bytes())
        sample["touch"]["initial_application"] = state
        task.write_json(path, sample)

    def segment(self, name, step, state="speaking", first=51000):
        from scripts.display_menu_observation import focus_steps
        folder = self.tools.parent.with_name("run-" + name)
        data = json.loads(self.tools.read_bytes())
        route = {k: v for k, _, v in focus_steps(step, state)}
        rows = [s for s in data["steps"] if s["step"] in route]
        for s in rows:
            name = s["step"]
            raw = json.loads((self.tools.parent / s["report"]).read_bytes())
            raw["touch"]["initial_application"] = route[name]
            s["visit"] = None
            if name == step:
                raw["touch"]["presentation"]["first_delay_us"] = first
                raw["reply_audio"] = [{"log_ms": 44, "written": 21, "decode_errors": 9}]
                raw["samples"][0]["memory"]["internal_min"] = 5
            if s == rows[-1]:
                raw["samples"][0].update(page={"value":"home"}, application={"value":"idle","phase":"settled"})
            path = folder / s["report"]
            path.parent.mkdir(parents=True)
            task.write_json(path, raw)
        task.write_json(folder / "report.json", dict(data, suite="focus", focus=step, target_state=state, steps=rows))
        return folder / "report.json"

    def test_two_focus_routes_keep_fixed_samples_and_comparable_deltas(self):
        menu, stop = "listening-menu-back", "reminder-stop"
        for step in (menu, stop):
            self.change_state(step, "listening")
        standby = self.tools.parent / "menu-open/report.json"
        sample = json.loads(standby.read_bytes())
        sample["face_pipeline"] = json.loads(self.voice.read_bytes())["face_pipeline"][:1]
        task.write_json(standby, sample)
        initial = task.verify_device(self.path, **self.args)
        self.assertEqual([a["id"] for a in initial["retest"]["actions"]], ["voice", menu, stop])
        current = task.verify_device(self.path, observations=[self.voice])
        self.assertEqual(task.show(self.path)["next_command"].split()[-2:], ["--focus", menu])
        before = current["retest"]["actions"][0]["metrics"][0]
        self.assertEqual((before["baseline"], before["candidate"], before["baseline_delta"]), (50000, 50000, None))
        self.assertEqual(before["missing"], 1)
        with (patch.object(device, "capture_identity", return_value=dict(
                usb_key="same-usb", hello=dict(boot_id="boot-after"))),
              patch.object(verify, "run_tools", side_effect=[self.segment("first", menu),
                           self.segment("second", menu, first=43000), self.segment("last", stop)]) as run):
            updated = task.verify_device(self.path, live=True, focus=menu)
            run.assert_called_once()
            self.assertEqual(run.call_args.kwargs["focus"], (menu, "speaking"))
            self.assertEqual(updated["budget"]["counts"], {"pending": 2, "passed": 46})
            done = next(a for a in updated["retest"]["actions"] if a["id"] == menu)
            self.assertEqual(done["metrics"][0]["baseline_delta"], 1000)
            self.assertIsNone(done["metrics"][0]["delta"])
            self.assertEqual(updated, task.verify_device(self.path))
            again = task.verify_device(self.path, live=True, focus=menu)
            done = next(a for a in again["retest"]["actions"] if a["id"] == menu)
            self.assertEqual(done["metrics"][0]["delta"], -8000)
            complete = task.verify_device(self.path, live=True, focus=stop)
        self.assertEqual(complete["next"], "feedback")
        self.assertEqual(complete["replies"], 3)
        self.assertEqual(complete["tools"], initial["tools"])
        self.assertEqual(complete["budget"]["counts"], {"passed": 48})
        retained = next(a for a in complete["retest"]["actions"] if a["id"] == menu)
        self.assertEqual(retained["metrics"][0]["delta"], -8000)
        self.assertEqual(task.show(self.path)["acceptance"], "pending")
        self.assertEqual(task.verify_device(self.path), complete)
        self.assertTrue((task.ROOT / initial["comparison"]).is_file())
        (task.ROOT / complete["prior_comparison"]["path"]).write_bytes(b"{}")
        self.assertEqual(task.show(self.path)["result"], "stale")

    def test_bad_focus_or_disconnection_keeps_last_checkpoint(self):
        step = "reminder-stop"
        self.change_state(step, "listening")
        first = task.verify_device(self.path, **self.args)
        with (patch.object(device, "capture_identity", return_value=dict(
                usb_key="same-usb", hello=dict(boot_id="boot-after"))),
              patch.object(verify, "run_tools", side_effect=OSError("USB lost"))):
            with self.assertRaises(OSError):
                task.verify_device(self.path, live=True, focus=step)
        for problem in ("action", "origin", "boot_id", "result", "steps", "initial_application", "visit"):
            path = self.segment(problem, step)
            child = path.parent / step / "report.json"
            data, raw = (json.loads(p.read_bytes()) for p in (path, child))
            if problem == "origin":
                raw["touch"]["presentation"]["origin"] = "reminder_due"
            elif problem == "steps":
                data["steps"].pop()
            elif problem == "visit":
                data["steps"][1]["visit"] = "reused"
            elif problem in ("action", "initial_application"):
                raw["touch"][problem] = "other"
            else:
                data[problem] = "other"
            task.write_json(path, data)
            task.write_json(child, raw)
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                task.verify_device(self.path, focus_report=(step, path))
        self.assertEqual(task.verify_device(self.path), first)
        with self.assertRaisesRegex(ValueError, "requires --live"):
            task.verify_device(self.path, focus=step)

    def test_reboot_prevents_a_focused_touch_on_another_boot(self):
        task.verify_device(self.path, **self.args)
        with (patch.object(device, "capture_identity", return_value=dict(
                usb_key="same-usb", hello=dict(boot_id="boot-new"))),
              patch.object(verify, "run_tools", side_effect=AssertionError("unexpected touch"))):
            with self.assertRaisesRegex(ValueError, "restarted"):
                task.verify_device(self.path, live=True, focus="reminder-stop")
        self.assertEqual(task.show(self.path)["next_stage"], "device-reconnect")

    def test_one_broken_reply_stays_visible(self):
        data = json.loads(self.voice.read_bytes())
        data["reply_audio"][1]["decode_errors"] = 1
        task.write_json(self.voice, data)
        report = task.verify_device(self.path, observations=[self.voice], **self.args)
        self.assertEqual(report["next"], "review")
        self.assertEqual(report["budget"]["first_issue"]["metric"], "decode_errors")
