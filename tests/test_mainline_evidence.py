"""Verify the candidate identity across build, installation, and device reports."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from protocol import studio_app_deployment as app
from tests.wifi_deployment_fixture import snapshot


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("mainline_evidence", ROOT / "scripts/mainline-evidence.py")
EVIDENCE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EVIDENCE)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


class MainlineEvidenceTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / "tmp"
        scratch.mkdir(exist_ok=True)
        folder = self.enterContext(tempfile.TemporaryDirectory(dir=scratch))
        self.root = Path(folder)
        self.build_run = self.root / "build-current"
        self.install_run = self.root / "install-current"
        self.display_report = self.install_run / "display-regression/report.json"
        self.face_report = self.install_run / "face-sequence/result.json"
        self.face_events = self.face_report.with_name("events.jsonl")
        self.build_run.mkdir()
        self.install_run.mkdir()

        flash, original, image = snapshot()
        self.elf_hash = app.sha(b"candidate")
        self.device_id, self.boot_id = "device-current", "boot-current"
        plan = app.prepare(flash, image, app.sha(b"board"), len(original), edition="E3c")
        app.persist(self.install_run, plan)
        self.plan_id = plan.id

        artifacts = {}
        for name, raw in (("xiaozhi.bin", image), ("xiaozhi.elf", b"candidate"),
                          ("report.json", b"{}")):
            target = self.build_run / name
            target.write_bytes(raw)
            artifacts[name] = {"path": str(target), "sha256": app.sha(raw), "bytes": len(raw)}
        (self.build_run / "report.json").rename(self.build_run / "archived-build-report.json")
        archived = self.build_run / "archived-build-report.json"
        artifacts["report.json"]["path"] = str(archived)
        write_json(self.build_run / "report.json", {
            "schema": "deskbot.idf_build/v1", "run": "build-current", "profile": "body-n32r16",
            "board": "esp_vocat", "stage": "verification", "exit_code": 0,
            "source_sha256": app.sha(b"source"), "app_elf_sha256": self.elf_hash, "artifacts": artifacts,
        })
        write_json(self.install_run / "wifi-pins.json", {
            "edition": "E3c", "rollback_edition": "rollback", "app_elf_sha256": self.elf_hash,
            "identity_sha256": plan.metadata["identity_sha256"], "candidate_sha256": app.sha(image),
            "candidate_bytes": len(image), "build_report_sha256": artifacts["report.json"]["sha256"],
            "original_bytes": len(original), "original_sha256": app.sha(original),
        })
        hello = {"device_id": self.device_id, "boot_id": self.boot_id,
                 "firmware": {"app_elf_sha256": self.elf_hash}}
        boot = {"hello": hello, "firmware_matches_candidate": True, "hardware_matches_target": True,
                "normal_boot": True, "periodic_identity_verified": True}
        end = app.START + len(plan.candidate)
        readback = {
            "method": "app_byte_readback_and_outside_app_device_md5",
            "app_byte_equal": True, "static_outside_app_equal": True, "nvs_equal": True,
            "app_bytes": len(plan.candidate), "app_sha256": app.sha(plan.candidate),
            "verified_ranges": [
                {"offset": 0, "bytes": app.START, "reference_sha256": app.sha(flash[:app.START])},
                {"offset": end, "bytes": app.FLASH - end, "reference_sha256": app.sha(flash[end:])},
            ],
        }
        write_json(self.install_run / "install-result.json", {
            "result": "candidate_installed", "boot": boot, "readback": readback,
        })
        app.Journal(self.install_run, plan).save("installed", boot=boot, readback=readback)
        write_json(self.install_run / "preflight.json", {
            "plan_id": plan.id, "rollback_target": "rollback", "rollback_sha256": app.sha(plan.rollback),
        })
        write_json(self.display_report, {
            "result": "passed", "suite": "basic", "app_elf_sha256": self.elf_hash,
            "device_id": self.device_id, "plan_id": self.plan_id, "boot_id": self.boot_id,
            "install_boot_id": self.boot_id,
            "steps": [
                {"step": step, "result": "observed", "boot_id": self.boot_id,
                 "samples": 2, "display_errors": 0, "uncompleted_tiles": 0}
                for step in ("menu-open", "muyu-tap", "menu-back", "start-listening", "return-idle")
            ],
        })
        write_json(self.face_report, {
            "expected_app_elf": self.elf_hash, "boot_id": self.boot_id,
            "complete": True, "dispatched": 1, "total": 1,
        })
        receipt = {"request_id": "expression-1", "target_id": self.device_id,
                   "boot_id": self.boot_id, "source": "device", "correlated": True}
        self.events = [
            {"event": "identity", "hello": hello},
            {"event": "request", "semantic": "happy", "request_id": "expression-1"},
            {"event": "dispatched", "semantic": "happy", "receipts": [
                dict(receipt, status="accepted"), dict(receipt, status="dispatched"),
            ]},
        ]
        self.write_face_events()

    def record_motion_generation(self, *, recorded=True, archived=True, compiled_bytes=None,
                                 character=None, wrong_character_id=False, wrong_draw_source=False):
        build_path = self.build_run / "report.json"
        build = json.loads(build_path.read_bytes())
        archive_record = build["artifacts"]["report.json"]
        archive_path = Path(archive_record["path"])
        header = self.build_run / "studio_procedural_motion.h"
        if compiled_bytes is None:
            compiled_bytes = ((f'#define DESKBOT_IS_VAMPIRE {int(character == "vampire")}\n'
                               f'#define DESKBOT_CHARACTER_ID "deskbot.{character}"\n').encode()
                              if character else b"generated header")
        header_bytes = compiled_bytes if character else b"generated header"
        header.write_bytes(header_bytes)
        input_hash = app.sha(b"motion JSON")
        generator_hash = app.sha(b"generator")
        source_sha256 = {
            "assets/procedural-face/motion.json": input_hash,
            "scripts/build-procedural-face.py": generator_hash,
            EVIDENCE.MOTION_HEADER: app.sha(compiled_bytes),
            "main/boards/esp_vocat/studio_voice_mouth.h": app.sha(b"speech adapter"),
        }
        for key, path in EVIDENCE.DRAW_SOURCE_PATHS.items():
            source_sha256[path] = app.sha(("draw source " + key).encode())
        archive = {
            "procedural_face": True,
            "source_sha256": source_sha256,
        }
        build["procedural_face"] = True
        if recorded:
            summary_path = self.build_run / "procedural-face-generation.json"
            generation = {
                "schema": "deskbot.procedural_face_generation/v1",
                "motion_schema": "deskbot.procedural_motion/v3" if character else "deskbot.procedural_motion/v2",
                "input": {"path": "assets/procedural-face/motion.json", "sha256": input_hash},
                "generator": {"path": "scripts/build-procedural-face.py", "sha256": generator_hash},
                "output": {"path": str(header), "sha256": app.sha(header_bytes), "bytes": len(header_bytes)},
            }
            if character:
                generation.update(character=character,
                                  character_id=("deskbot.other" if wrong_character_id else f"deskbot.{character}"),
                                  renderer={"path": "main/boards/esp_vocat/character_raster.inc",
                                            "sha256": source_sha256["main/boards/esp_vocat/character_raster.inc"]},
                                  speech_adapter={"path": "main/boards/esp_vocat/studio_voice_mouth.h",
                                                  "sha256": source_sha256["main/boards/esp_vocat/studio_voice_mouth.h"]},
                                  draw_source={key: {"path": path,
                                                     "sha256": (app.sha(b"wrong draw source") if wrong_draw_source and key == "character_raster"
                                                                else source_sha256[path])}
                                               for key, path in EVIDENCE.DRAW_SOURCE_PATHS.items()})
            write_json(summary_path, generation)
            generation["summary_path"] = summary_path.relative_to(ROOT).as_posix()
            build["procedural_face_generation"] = generation
            if archived:
                archive["procedural_face_generation"] = generation
        write_json(archive_path, archive)
        archive_record.update(sha256=app.sha(archive_path.read_bytes()), bytes=archive_path.stat().st_size)
        write_json(build_path, build)
        pins_path = self.install_run / "wifi-pins.json"
        pins = json.loads(pins_path.read_bytes())
        pins["build_report_sha256"] = archive_record["sha256"]
        write_json(pins_path, pins)

    def test_motion_generation_matches_the_compiled_input(self):
        self.record_motion_generation()
        report = self.summarize()
        self.assertEqual(report["result"], "passed")
        self.assert_check(report, "procedural_face_generation_binding", "passed")
        self.assertEqual(report["candidate"]["compiled_procedural_face_motion_sha256"],
                         app.sha(b"generated header"))

    def test_character_generation_binds_identity_and_complete_draw_source(self):
        self.record_motion_generation(character="cowboy")
        self.assert_check(self.summarize(), "procedural_face_generation_binding", "passed")

    def test_character_generation_rejects_an_unmatched_role_identity(self):
        self.record_motion_generation(character="cowboy", wrong_character_id=True)
        self.assert_check(self.summarize(), "procedural_face_generation_binding", "failed")

    def test_character_generation_rejects_a_changed_draw_source(self):
        self.record_motion_generation(character="cowboy", wrong_draw_source=True)
        self.assert_check(self.summarize(), "procedural_face_generation_binding", "failed")

    def test_historical_build_without_generation_record_fails_automatic_check(self):
        self.record_motion_generation(recorded=False)
        report = self.summarize()
        self.assertEqual(report["result"], "failed")
        self.assert_check(report, "procedural_face_generation_binding", "not_recorded")
        self.assertEqual(report["candidate"]["compiled_procedural_face_motion_sha256"],
                         app.sha(b"generated header"))

    def test_different_compiled_motion_is_rejected(self):
        self.record_motion_generation(compiled_bytes=b"older header")
        report = self.summarize()
        self.assertEqual(report["result"], "failed")
        self.assert_check(report, "procedural_face_generation_binding", "failed")

    def test_generated_header_must_be_retained(self):
        self.record_motion_generation()
        (self.build_run / "studio_procedural_motion.h").unlink()
        self.assert_check(self.summarize(), "procedural_face_generation_binding", "failed")

    def test_build_without_archived_generation_record_is_rejected(self):
        self.record_motion_generation(archived=False)
        report = self.summarize()
        self.assertEqual(report["result"], "failed")
        self.assert_check(report, "procedural_face_generation_binding", "failed")

    def test_generation_inputs_must_match_the_compiled_source_manifest(self):
        self.record_motion_generation()
        build_path = self.build_run / "report.json"
        build = json.loads(build_path.read_bytes())
        archive_path = Path(build["artifacts"]["report.json"]["path"])
        archived = json.loads(archive_path.read_bytes())
        changed = app.sha(b"modified motion")
        build["procedural_face_generation"]["input"]["sha256"] = changed
        archived["procedural_face_generation"]["input"]["sha256"] = changed
        summary_path = self.build_run / "procedural-face-generation.json"
        summary = json.loads(summary_path.read_bytes())
        summary["input"]["sha256"] = changed
        write_json(summary_path, summary)
        write_json(archive_path, archived)
        record = build["artifacts"]["report.json"]
        record.update(sha256=app.sha(archive_path.read_bytes()), bytes=archive_path.stat().st_size)
        pins_path = self.install_run / "wifi-pins.json"
        pins = json.loads(pins_path.read_bytes())
        pins["build_report_sha256"] = record["sha256"]
        write_json(pins_path, pins)
        write_json(build_path, build)
        report = self.summarize()
        self.assertEqual(report["result"], "failed")
        self.assert_check(report, "procedural_face_generation_binding", "failed")

    def test_generation_summary_must_match_the_archived_record(self):
        self.record_motion_generation()
        path = self.build_run / "procedural-face-generation.json"
        summary = json.loads(path.read_bytes())
        summary["input"]["sha256"] = app.sha(b"other motion")
        write_json(path, summary)
        self.assert_check(self.summarize(), "procedural_face_generation_binding", "failed")

    def write_face_events(self):
        self.face_events.write_text("".join(json.dumps(row) + "\n" for row in self.events), encoding="utf-8")

    def summarize(self, screen="pending", voice="pending", alarm=None):
        return EVIDENCE.build_evidence(self.build_run / "report.json", self.install_run,
                                       self.display_report, self.face_report, screen, voice, alarm)

    def assert_check(self, report, name, result):
        check = next(item for item in report["automatic_checks"]["checks"] if item["name"] == name)
        self.assertEqual(check["result"], result)

    def test_verified_installation_preserves_pending_manual_states_and_rollback(self):
        report = self.summarize()
        self.assertEqual(report["result"], "passed")
        self.assertEqual(report["acceptance"], "pending")
        self.assertEqual(report["manual_acceptance"], {"screen": "pending", "three_round_voice": "pending"})
        self.assertEqual(report["installation"]["rollback"]["app_elf_sha256"], app.sha(b"original"))
        self.assertFalse(report["installation"]["rollback"]["same_app_as_candidate"])

    def test_older_build_report_can_point_to_the_same_binary(self):
        path = self.install_run / "wifi-pins.json"
        pins = json.loads(path.read_bytes())
        pins["build_report_sha256"] = "f" * 64
        write_json(path, pins)
        report = self.summarize()
        self.assertEqual(report["result"], "passed")
        self.assert_check(report, "build_report_binding", "same_artifact")

    def test_missing_outside_app_range_fails_even_with_positive_readback_flags(self):
        path = self.install_run / "install-result.json"
        install = json.loads(path.read_bytes())
        install["readback"]["verified_ranges"].pop()
        write_json(path, install)
        plan = app.load(self.install_run)
        app.Journal(self.install_run, plan).save("installed", boot=install["boot"], readback=install["readback"])
        report = self.summarize()
        self.assertEqual(report["result"], "failed")
        self.assert_check(report, "installation_readback_and_boot", "failed")

    def test_display_step_from_another_boot_cannot_pass_manual_acceptance(self):
        display = json.loads(self.display_report.read_bytes())
        display["steps"][0]["boot_id"] = "boot-old"
        write_json(self.display_report, display)
        report = self.summarize("passed", "passed")
        self.assertEqual(report["acceptance"], "failed")
        self.assert_check(report, "display_regression_matches", "failed")

    def test_same_candidate_remains_verifiable_after_a_device_reboot(self):
        observed_boot = "boot-after-usb-reconnect"
        display = json.loads(self.display_report.read_bytes())
        display["boot_id"] = observed_boot
        for step in display["steps"]:
            step["boot_id"] = observed_boot
        write_json(self.display_report, display)

        face = json.loads(self.face_report.read_bytes())
        face["boot_id"] = observed_boot
        write_json(self.face_report, face)
        for row in self.events:
            if row["event"] == "identity":
                row["hello"]["boot_id"] = observed_boot
            elif row["event"] == "dispatched":
                for receipt in row["receipts"]:
                    receipt["boot_id"] = observed_boot
        self.write_face_events()

        report = self.summarize()
        self.assertEqual(report["result"], "passed")
        self.assertEqual(report["acceptance"], "pending")
        self.assertEqual(report["installation"]["boot_id"], self.boot_id)
        self.assertEqual(report["automatic_checks"]["boot_id"], observed_boot)
        self.assert_check(report, "display_regression_matches", "passed")
        self.assert_check(report, "face_sequence_matches", "passed")

    def test_alarm_management_acceptance_is_bound_to_the_same_candidate(self):
        for status in ("passed", "pending", "failed"):
            with self.subTest(alarm=status):
                report = self.summarize("passed", "passed", status)
                self.assertEqual(report["result"], "passed")
                self.assertEqual(report["acceptance"], status)
                self.assertEqual(report["manual_acceptance"]["alarm_management"], status)

    def test_wrong_expression_fingerprint_fails_the_summary(self):
        face = json.loads(self.face_report.read_bytes())
        face["expected_app_elf"] = "f" * 64
        write_json(self.face_report, face)
        self.assert_check(self.summarize(), "face_sequence_matches", "failed")

    def test_expression_summary_requires_the_correlated_device_receipt(self):
        self.events[-1]["receipts"][-1]["target_id"] = "device-other"
        self.write_face_events()
        self.assert_check(self.summarize(), "face_sequence_matches", "failed")

    def test_changed_rollback_bytes_are_rejected_by_the_install_plan(self):
        path = self.install_run / "rollback-app-union.bin"
        path.write_bytes(path.read_bytes()[:-1] + b"\0")
        with self.assertRaisesRegex(ValueError, "saved recovery bytes differ"):
            self.summarize()


if __name__ == "__main__":
    unittest.main()
