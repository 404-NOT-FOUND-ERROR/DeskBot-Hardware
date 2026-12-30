"""Exercise declared build options and exact archived-artifact verification."""

from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import build_recipes as recipes
from tests.test_agent_development import build


class BuildRecipeTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def archive(self):
        run = self.folder / "build-ab123456"
        run.mkdir()
        recipe = recipes.resolve_recipe("offline-ci")
        report = {
            "schema": "deskbot.idf_build/v1", "run": run.name, "action": "build",
            "profile": recipe["profile"], "stage": "verification", "exit_code": 0,
            "recipe": recipe, "recipe_catalog_sha256": recipes.digest(recipes.CATALOG),
            "task_run_id": "task-ab123456", **recipe["features"], "artifacts": {},
            "release_target": {"minimum_app_headroom_bytes": 1048576},
            "app_headroom_bytes": 2000000, "protected_equal": {"bootloader": True},
            "compiled_replacements": {},
        }
        data = {
            "xiaozhi.bin": b"app image", "xiaozhi.elf": b"elf image",
            "partition_table/partition-table.bin": b"partition table",
        }
        for name in ("esp_udp.cc", "lv_mem_core_clib.c", "lvgl_bridge_v9.c"):
            data["deskbot-display/" + name] = name.encode()
        for name, raw in data.items():
            candidate = run / "artifacts" / name
            candidate.parent.mkdir(parents=True, exist_ok=True)
            candidate.write_bytes(raw)
            report["artifacts"][name] = {
                "path": str(candidate), "archive_path": candidate.relative_to(run).as_posix(),
                "bytes": len(raw), "sha256": recipes.digest(candidate),
            }
            if name.startswith("deskbot-display/"):
                report["compiled_replacements"][Path(name).name] = {
                    "path": name, "sha256": recipes.digest(candidate),
                }
        report["app_elf_sha256"] = report["artifacts"]["xiaozhi.elf"]["sha256"]
        report["release_target"]["partition_table_sha256"] = report["artifacts"]["partition_table/partition-table.bin"]["sha256"]
        receipt = {
            "app_elf_sha256": report["app_elf_sha256"],
            "app": {key: report["artifacts"]["xiaozhi.bin"][key] for key in ("bytes", "sha256")},
            "recipe": recipe, "task_run_id": report["task_run_id"], "lab": True,
            "sample_pages": recipe["features"]["sample_pages"],
        }
        candidate = run / "wifi/expression/build/report.json"
        candidate.parent.mkdir(parents=True)
        candidate.write_text(json.dumps(receipt), encoding="utf-8")
        report["artifacts"]["report.json"] = {
            "path": str(candidate), "archive_path": candidate.relative_to(run).as_posix(),
            "bytes": candidate.stat().st_size, "sha256": recipes.digest(candidate),
        }
        path = run / "report.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        return path, report, recipe

    def test_recipes_select_existing_flags_and_old_profile_entry_still_works(self):
        catalog = recipes.load_recipes()
        self.assertEqual(set(catalog), {"daily", "diagnostic", "offline-ci"})
        self.assertFalse(catalog["daily"]["features"]["display_lab"])
        self.assertTrue(catalog["diagnostic"]["features"]["display_lab"])
        self.assertEqual(catalog["offline-ci"]["pairing"], "loopback")
        for arguments in (
            ["doctor"],
            ["build", "--recipe", "offline-ci"],
            ["build", "--profile", build.PUBLIC_PROFILE],
        ):
            with (patch.object(sys, "argv", ["idf-build.py", *arguments]),
                  patch.object(build, "firmware_python", return_value=sys.executable),
                  patch.object(build, "execute", return_value=0) as execute):
                self.assertEqual(build.main(), 0)
                self.assertEqual(execute.call_args.kwargs.get("recipe"), catalog["offline-ci"] if "--recipe" in arguments else None)
        for arguments in (
            ["build", "--recipe", "daily"],
            ["build", "--recipe", "daily", "--wifi-profile", "tmp/pair", "--display-lab"],
            ["build", "--recipe", "offline-ci", "--wifi-profile", "tmp/pair"],
            ["build", "--recipe", "offline-ci", "--sensor-lab", "imu"],
            ["build", "--recipe", "offline-ci", "--profile", build.PUBLIC_PROFILE],
            ["verify", "--run", "latest"],
        ):
            with patch.object(sys, "argv", ["idf-build.py", *arguments]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    build.main()
                self.assertEqual(error.exception.code, 2)

    def test_build_and_doctor_forward_validated_options_to_toolchain_python(self):
        for action in ("build", "doctor"):
            args = [action, "--recipe", "offline-ci", "--task-run-id", "task-ab123456"]
            with (patch.object(sys, "argv", ["idf-build.py", *args]),
                  patch.object(build, "firmware_python", return_value="idf-python"),
                  patch.object(build.subprocess, "call", return_value=37) as launch,
                  patch.object(build, "execute") as execute):
                self.assertEqual(build.main(), 37)
                launch.assert_called_once_with(["idf-python", "-B", str(Path(build.__file__).resolve()), *args])
                execute.assert_not_called()

    def test_recipe_is_recorded_and_passed_to_the_existing_builder(self):
        recipe = recipes.resolve_recipe("offline-ci")
        run = self.folder / "build-1234abcd"
        run.mkdir()
        source = self.folder / "pair"
        with (patch.object(build, "preflight", return_value=({"release_target": {}}, {}, {})),
              patch.object(build, "loopback_profile", return_value=source),
              patch.object(build, "prepare_daily_profile", return_value={}) as prepare,
              patch.object(build, "build") as compile_build,
              contextlib.redirect_stdout(io.StringIO())):
            def complete(report, env, lock, log, folder):
                self.assertEqual(report["recipe"], recipe)
                self.assertTrue(report["procedural_face"])
                self.assertTrue(report["display_lab"])
                self.assertTrue(report["frame_deadline"])
                report.update(stage="verification", artifacts={})
            compile_build.side_effect = complete
            self.assertEqual(build.execute("build", build.PROFILE, recipe=recipe, run_directory=run,
                                           task_run_id="task-ab123456"), 0)
            self.assertEqual(prepare.call_args.args[0], source)
        report = json.loads((run / "report.json").read_bytes())
        self.assertEqual(report["task_run_id"], "task-ab123456")
        self.assertEqual(report["state"], "passed")
        self.assertEqual(report["progress"][0]["stage"], "preflight")

    def test_archive_can_be_verified_after_relocation_and_detects_corruption(self):
        path, _, recipe = self.archive()
        moved = self.folder / "downloaded" / path.parent.name
        shutil.copytree(path.parent, moved)
        shutil.rmtree(path.parent)
        result = recipes.verify_build_report(moved / "report.json", recipe=recipe, task_run_id="task-ab123456")
        self.assertEqual(result["artifact_count"], 7)
        (moved / "artifacts/xiaozhi.bin").write_bytes(b"corrupted")
        with self.assertRaisesRegex(ValueError, "artifact differs"):
            recipes.verify_build_report(moved / "report.json", recipe=recipe)

    def test_protected_inputs_retain_diagnostics_and_compare_every_byte(self):
        accepted = {}
        for name in recipes.PROTECTED:
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(bytes(40) + b"v5.5.5-dirty\0" + bytes(24))
            accepted[name] = {"sha256": recipes.digest(path)}
        result = {}
        build.verify_protected_outputs(self.folder, accepted, result)
        self.assertEqual(result["bootloader_idf_label"], "v5.5.5-dirty")
        self.assertEqual(set(result["protected_sha256"]), set(recipes.PROTECTED))
        boot = self.folder / recipes.BOOT_IMAGE
        pristine = boot.read_bytes()
        for offset in (0, 46, len(pristine) - 1):
            raw = bytearray(pristine)
            raw[offset] ^= 1
            boot.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, recipes.BOOT_IMAGE):
                build.verify_protected_outputs(self.folder, accepted, result)
            self.assertFalse(result["protected_equal"][recipes.BOOT_IMAGE])
            self.assertEqual(result["protected_sha256"][recipes.BOOT_IMAGE], recipes.digest(boot))
            self.assertEqual(boot.read_bytes(), raw)

    def test_archive_rechecks_the_six_protected_hashes_against_the_reference(self):
        path, report, _ = self.archive()
        inputs = build.n32r16_preflight()["release_inputs"]
        self.assertIn("firmware/releases/esp_vocat_n32r16/" + build.BOOT_COMPONENT, inputs)
        accepted = json.loads(recipes.DAILY_REFERENCE.read_bytes())["artifacts"]
        expected = {name: accepted[name]["sha256"] for name in recipes.PROTECTED}
        report.update(release_inputs=inputs, protected_equal=dict.fromkeys(recipes.PROTECTED, True),
                      protected_sha256=expected, bootloader_idf_label="v5.5.5-dirty")
        path.write_text(json.dumps(report), encoding="utf-8")
        self.assertEqual(recipes.verify_build_report(path)["result"], "passed")
        for field in ("protected_sha256", "protected_equal", "bootloader_idf_label"):
            broken = {k: v for k, v in report.items() if k != field}
            path.write_text(json.dumps(broken), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "protected N32R16"):
                recipes.verify_build_report(path)
        for name in recipes.PROTECTED:
            report["protected_sha256"] = {**expected, name: "0" * 64}
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "protected N32R16"):
                recipes.verify_build_report(path)

    def test_sample_page_requires_loopback_and_matches_both_receipts(self):
        path, report, _ = self.archive()
        receipt_path = path.parent / "wifi/expression/build/report.json"
        receipt = json.loads(receipt_path.read_bytes())

        def record():
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            report["artifacts"]["report.json"].update(bytes=receipt_path.stat().st_size,
                                                       sha256=recipes.digest(receipt_path))
            path.write_text(json.dumps(report), encoding="utf-8")
            return recipes.verify_build_report(path)

        receipt.pop("sample_pages")
        with self.assertRaisesRegex(ValueError, "installation receipt"):
            record()
        report["recipe"]["pairing"] = "local"
        receipt["recipe"]["pairing"] = "local"
        receipt.update(lab=False, sample_pages=True)
        with self.assertRaisesRegex(ValueError, "recorded recipe"):
            record()
        # Older v1 archives have no sample flag anywhere.
        for document in (report, receipt):
            document["recipe"]["pairing"] = "loopback"
            document["recipe"]["features"].pop("sample_pages")
            document.pop("sample_pages")
        receipt["lab"] = True
        self.assertEqual(record()["result"], "passed")
        report["sample_pages"] = True
        with self.assertRaisesRegex(ValueError, "recorded recipe"):
            record()

    def test_report_rejects_a_different_task_configuration_and_missing_components(self):
        path, report, recipe = self.archive()
        for change in (
            {"task_run_id": "task-1234abcd"},
            {"frame_deadline": False},
            {"compiled_replacements": {}},
            {"app_headroom_bytes": 1},
        ):
            damaged = {**deepcopy(report), **change}
            path.write_text(json.dumps(damaged), encoding="utf-8")
            with self.assertRaises(ValueError):
                recipes.verify_build_report(path, recipe=recipe, task_run_id="task-ab123456")
        path.write_text(json.dumps(report), encoding="utf-8")
        outside = self.folder / "outside.bin"
        outside.write_bytes(b"app image")
        report["artifacts"]["xiaozhi.bin"]["archive_path"] = "../outside.bin"
        path.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "artifact differs"):
            recipes.verify_build_report(path, recipe=recipe)

    def test_device_pairing_digest_tracks_credentials_without_recording_them(self):
        root = self.folder.resolve()
        for channel, header in (("touch", "head_touch_wifi.local.h"), ("expression", "wifi_expression.local.h")):
            target = root / "tmp/pair" / channel
            target.mkdir(parents=True)
            for name in (header, "device-token.txt", "server-cert.pem"):
                (target / name).write_text("private-value", encoding="utf-8")
            (target / "receiver.json").write_text(json.dumps({
                "lab": False, "token_file": "device-token.txt", "cert_file": "server-cert.pem",
            }), encoding="utf-8")
        with patch.object(recipes, "ROOT", root):
            before = recipes.local_pairing(root / "tmp/pair")
            (root / "tmp/pair/touch/device-token.txt").write_text("renewed", encoding="utf-8")
            after = recipes.local_pairing(root / "tmp/pair")
            self.assertNotEqual(before["sha256"], after["sha256"])
            self.assertNotIn("private-value", json.dumps(before))
            (root / "tmp/pair/touch/receiver.json").write_text('{"lab": true}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "lab=false"):
                recipes.local_pairing(root / "tmp/pair")

    def test_lcd_dma_policy_requires_the_archived_driver_and_matching_receipt(self):
        path, report, recipe = self.archive()
        policy = {"reserved_at_startup": False, "bytes_per_slot": None, "queue_depth": 2}
        report["lcd_color_dma"] = policy
        lcd = path.parent / "artifacts/deskbot-display/esp_lcd_panel_io_spi.c"
        lcd.write_bytes(b"reviewed LCD driver")
        name = "deskbot-display/esp_lcd_panel_io_spi.c"
        report["artifacts"][name] = {"path": str(lcd), "archive_path": lcd.relative_to(path.parent).as_posix(),
                                     "bytes": lcd.stat().st_size, "sha256": recipes.digest(lcd)}
        report["compiled_replacements"][lcd.name] = {"path": name, "sha256": recipes.digest(lcd)}
        receipt_path = path.parent / "wifi/expression/build/report.json"
        receipt = json.loads(receipt_path.read_bytes())
        receipt["lcd_color_dma"] = policy
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        report["artifacts"]["report.json"].update(bytes=receipt_path.stat().st_size,
                                                   sha256=recipes.digest(receipt_path))
        path.write_text(json.dumps(report), encoding="utf-8")
        self.assertEqual(recipes.verify_build_report(path, recipe=recipe)["artifact_count"], 8)
        archived_source = report["artifacts"].pop(name)
        path.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "missing or mismatched compiled source"):
            recipes.verify_build_report(path)
        report["artifacts"][name] = archived_source
        del report["compiled_replacements"][lcd.name]
        path.write_text(json.dumps(report), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "compiled-component"):
            recipes.verify_build_report(path, recipe=recipe)


if __name__ == "__main__":
    unittest.main()
