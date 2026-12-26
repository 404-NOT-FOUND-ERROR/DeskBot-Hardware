from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from firmware.body.scripts.display_menu_layout import LAYOUT, load_layout
from firmware.body.scripts.tool_scenes import compile_scenes
from scripts.build_log import ROOT
from scripts.display_menu_contract import SCHEMA, build_contract


class DisplayMenuContractTests(unittest.TestCase):
    def test_contract_is_compiled_from_the_canonical_layout(self):
        contract = build_contract()
        scenes = compile_scenes(load_layout())
        self.assertEqual(contract["schema"], SCHEMA)
        self.assertEqual(contract["source"], "firmware/body/main/boards/esp_vocat/display-menu-layout.json")
        self.assertEqual(contract["source_sha256"], sha256(LAYOUT.read_bytes()).hexdigest())
        self.assertEqual(contract["screen"], {"width": 360, "height": 360})
        self.assertEqual(contract["scenes"], scenes)
        uses = [f"{scene}.{name}" for scene, objects in scenes.items() for name, spec in objects.items()
                if spec["component"] == "pill_button"]
        self.assertEqual(contract["components"]["pill_button"]["uses"], uses)

    def test_object_filter_keeps_snapshot_identity_and_all_component_references(self):
        full = build_contract()
        memo = build_contract(scene="memo")
        self.assertEqual(memo["scenes"], {"memo": full["scenes"]["memo"]})
        cancel = build_contract(scene="memo", object_id="cancel")
        self.assertEqual(cancel["scenes"], {"memo": {"cancel": full["scenes"]["memo"]["cancel"]}})
        self.assertEqual(cancel["components"]["pill_button"], full["components"]["pill_button"])
        self.assertEqual(cancel["compiled_sha256"], full["compiled_sha256"])
        self.assertEqual(build_contract(scene="woodfish")["components"], {})

    def test_alternate_layout_reports_changes_at_their_scope(self):
        original = build_contract()
        layout = json.loads(LAYOUT.read_bytes())
        layout["tool_ui"]["memo_face"]["confirm_gap"] += 2
        layout["shared"]["components"]["pill_button"]["style"]["pressed_opacity"] = 199
        with tempfile.TemporaryDirectory() as folder:
            alternate = Path(folder) / "layout.json"
            alternate.write_text(json.dumps(layout, ensure_ascii=False), encoding="utf-8")
            changed = build_contract(alternate)
            self.assertEqual(changed["source"], alternate.resolve().as_posix())
        self.assertNotEqual(changed["source_sha256"], original["source_sha256"])
        self.assertNotEqual(changed["compiled_sha256"], original["compiled_sha256"])
        self.assertNotEqual(changed["scenes"]["memo"]["cancel"]["rect"], original["scenes"]["memo"]["cancel"]["rect"])
        self.assertEqual(changed["scenes"]["timer"]["run"]["rect"], original["scenes"]["timer"]["run"]["rect"])
        self.assertEqual(changed["scenes"]["timer"]["run"]["pressed_opacity"], 199)
        self.assertEqual(changed["scenes"]["woodfish"], original["scenes"]["woodfish"])

    def test_contract_reports_invalid_filters(self):
        with self.assertRaisesRegex(ValueError, "--object requires --scene"):
            build_contract(object_id="cancel")
        with self.assertRaisesRegex(ValueError, "unknown tool scene 'missing'.*memo"):
            build_contract(scene="missing")
        with self.assertRaisesRegex(ValueError, "unknown object memo.missing.*cancel"):
            build_contract(scene="memo", object_id="missing")


class DisplayMenuContractCliTests(unittest.TestCase):
    def run_cli(self, *arguments):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/dev-module.py"), *arguments],
            cwd=ROOT, text=True, encoding="utf-8", capture_output=True,
        )

    def test_scoped_queries_use_the_module_entry_point(self):
        for arguments, expected in [
            (["--scene", "memo"], build_contract(scene="memo")),
            (["--scene", "memo", "--object", "cancel"], build_contract(scene="memo", object_id="cancel")),
        ]:
            with self.subTest(arguments=arguments):
                result = self.run_cli("display-menu", "contract", *arguments)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), expected)

    def test_export_writes_the_full_contract_and_creates_parent_directories(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "scene export" / "场景.json"
            result = self.run_cli("display-menu", "contract", "--output", str(output))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(Path(result.stdout.strip()), output.resolve())
            self.assertEqual(json.loads(output.read_bytes()), build_contract())
            self.assertFalse(output.with_suffix(".tmp").exists())

    def test_alternate_layout_is_used_for_queries(self):
        layout = json.loads(LAYOUT.read_bytes())
        layout["tool_ui"]["memo_face"]["confirm_gap"] += 2
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "alternate layout.json"
            source.write_text(json.dumps(layout, ensure_ascii=False), encoding="utf-8")
            result = self.run_cli("display-menu", "contract", "--layout", str(source),
                                  "--scene", "memo", "--object", "cancel")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), build_contract(source, scene="memo", object_id="cancel"))

    def test_invalid_filters_and_flags_have_concise_errors(self):
        for arguments, message in [
            (["display-menu", "contract", "--object", "cancel"], "--object requires --scene"),
            (["display-menu", "contract", "--scene", "missing"], "unknown tool scene"),
            (["display-menu", "contract", "--scene", "memo", "--object", "missing"], "unknown object"),
            (["display-menu", "show", "--scene", "memo"], "--scene and --object apply to contract"),
            (["display-menu", "contract", "--firmware"], "--firmware applies to preview"),
            (["display-menu", "contract", "--browser"], "--browser requires a module with a browser check"),
            (["realtime-face", "contract"], "realtime-face has no scene contract"),
        ]:
            with self.subTest(arguments=arguments):
                result = self.run_cli(*arguments)
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_export_preserves_source_and_writer_staging_paths(self):
        source_bytes = LAYOUT.read_bytes()
        result = self.run_cli("display-menu", "contract", "--output", str(LAYOUT))
        self.assertEqual(result.returncode, 2)
        self.assertIn("overwrite an input layout", result.stderr)
        self.assertEqual(LAYOUT.read_bytes(), source_bytes)
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "layout.tmp"
            source.write_bytes(source_bytes)
            result = self.run_cli("display-menu", "contract", "--layout", str(source),
                                  "--output", str(source.with_suffix(".json")))
            self.assertEqual(result.returncode, 2)
            self.assertIn("overwrite an input layout", result.stderr)
            self.assertEqual(source.read_bytes(), source_bytes)
            self.assertFalse(source.with_suffix(".json").exists())


if __name__ == "__main__":
    unittest.main()
