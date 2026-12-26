"""Keep module execution inputs separate from navigation references."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import dev_module_checks as checks


class DevModuleChecksTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(checks, "ROOT", self.root))
        self.module = {"id": "fixture", "check_python_imports": ["PIL.Image"]}
        self.failure = subprocess.CompletedProcess([], 1, "311\n", "ModuleNotFoundError: No module named PIL")
        self.success = subprocess.CompletedProcess([], 0, "311\n", "")

    def test_history_and_reference_are_optional_but_preview_and_observation_code_are_required(self):
        paths = ["source.py", "interface.h", "test.py", "fixture.json", "preview.js", "runner.py", "browser.py"]
        for path in paths:
            (self.root / path).write_text("", encoding="utf-8")
        module = {
            "sources": {"source": "source.py"}, "interfaces": {"api": "interface.h"},
            "check": ["test.py::One.test"], "check_inputs": ["fixture.json"],
            "browser_check": "browser.py", "history": {"stale": "docs/not-current.md"},
            "preview": {"design_reference": "docs/design.html", "interactions": "preview.js"},
            "observation": {"runner": "runner.py"},
        }
        self.assertEqual(checks.module_files(module), paths)
        (self.root / "runner.py").unlink()
        with self.assertRaisesRegex(ValueError, "runner.py"):
            checks.module_files(module)

    def test_feature_evidence_tracks_source_and_test_content_across_checkouts(self):
        feature = {"layout": "layout.json", "files": {"controller": "controller.h"}, "checks": ["test.py::Case.test"]}
        for name in ("layout.json", "controller.h", "test.py"):
            (self.root / name).write_bytes(b"example\r\n")
        initial = checks.feature_revision(feature)
        for name in ("layout.json", "controller.h", "test.py"):
            path = self.root / name
            path.write_bytes(b"changed\n")
            self.assertNotEqual(checks.feature_revision(feature), initial)
            path.write_bytes(b"example\n")
            self.assertEqual(checks.feature_revision(feature), initial)

    def test_explicit_host_python_is_selected_after_import_probe(self):
        executable = self.root / "python.exe"
        executable.touch()
        env = {"DESKBOT_HOST_PYTHON": str(executable), "DESKBOT_HOST_PYTHONPATH": str(self.root),
               "PYTHONUTF8": "1", "PYTHONPATH": "existing"}
        with patch.object(checks.subprocess, "run", return_value=self.success) as probe:
            selected, child_env = checks.resolve_check_python(self.module, env)
        self.assertEqual(selected, str(executable))
        self.assertEqual(child_env["PYTHONUTF8"], "1")
        self.assertEqual(child_env["PYTHONPATH"], str(self.root) + checks.os.pathsep + "existing")
        self.assertEqual(env["PYTHONPATH"], "existing")
        self.assertIn("importlib.import_module('PIL.Image')", probe.call_args.args[0][-1])

    def test_current_python_avoids_toolchain_lookup(self):
        with (patch.object(checks, "firmware_python") as lookup,
              patch.object(checks.subprocess, "run", return_value=self.success) as probe):
            self.assertEqual(checks.resolve_check_python(self.module, {}), (checks.sys.executable, {}))
            checks.resolve_check_python({"id": "ordinary"}, {})
            probe.assert_called_once()
            lookup.assert_not_called()

    def test_failure_uses_only_matching_version_in_child_environment(self):
        supplement = self.root / "tmp/agent-development/python311-host-deps"
        supplement.mkdir(parents=True)
        missing = subprocess.CompletedProcess([], 1, "313\n", "PIL missing")
        with (patch.object(checks, "firmware_python", return_value="idf-python"),
              patch.object(checks.subprocess, "run", side_effect=[missing, self.failure, self.success])):
            selected, env = checks.resolve_check_python(self.module, {})
        self.assertEqual(selected, "idf-python")
        self.assertEqual(env["PYTHONPATH"], str(supplement))

    def test_bad_host_settings_do_not_fall_back_silently(self):
        for key in ("DESKBOT_HOST_PYTHON", "DESKBOT_HOST_PYTHONPATH"):
            with self.assertRaisesRegex(ValueError, key):
                checks.resolve_check_python(self.module, {key: str(self.root / "missing")})

    def test_missing_required_import_reports_how_to_select_a_runtime(self):
        with (patch.object(checks.subprocess, "run", return_value=self.failure),
              patch.object(checks, "firmware_python") as lookup):
            with self.assertRaisesRegex(ValueError, "DESKBOT_HOST_PYTHONPATH.*No module named PIL"):
                checks.resolve_check_python(self.module, {"DESKBOT_HOST_PYTHON": checks.sys.executable})
            lookup.assert_not_called()

    def test_successful_browser_exit_requires_passing_evidence(self):
        report = self.root / "results.json"
        with self.assertRaisesRegex(ValueError, "did not produce a report"):
            checks.verify_browser_report(report)
        for result in ("{}", "[]", "{", '{"result":"failed"}'):
            report.write_text(result, encoding="utf-8")
            with self.assertRaises(ValueError):
                checks.verify_browser_report(report)
        report.write_text('{"result":"passed"}', encoding="utf-8")
        checks.verify_browser_report(report)


if __name__ == "__main__":
    unittest.main()
