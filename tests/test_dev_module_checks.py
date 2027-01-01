"""Keep module execution inputs separate from navigation references."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import dev_module_checks as checks
from scripts.dev_impact import ImpactIndex, changed_paths, reverse_includes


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


class ImpactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = ImpactIndex()

    def plan(self, *files):
        return self.index.analyze(self.index.resolve(name) for name in files)

    def test_gesture_is_one_module_with_two_traces_and_no_recursive_fanout(self):
        report = self.plan("touch_sensor.cc")
        self.assertEqual(report["modules"]["direct"], ["daily-interaction"])
        self.assertEqual(report["capabilities"], ["touch"])
        self.assertEqual(report["related"], ["connect", "face", "voice"])
        self.assertEqual(report["modules"]["linked"], ["realtime-face", "xiaozhi-voice"])
        self.assertEqual([s["id"] for s in report["scenarios"]], ["head-touch", "touch-chat"])
        self.assertEqual([t["id"] for t in report["templates"]], ["touch", "focus"])
        self.assertFalse(any(t["runnable"] for t in report["templates"]))
        self.assertFalse(report["references"])

    def test_policy_traces_both_indirect_consumers_and_the_simulator_at_real_lines(self):
        report = self.plan("interaction_policy.h")
        self.assertEqual(report["capabilities"], ["timers", "touch"])
        self.assertEqual(report["modules"]["direct"], ["daily-interaction", "display-menu"])
        edges = {(Path(e["path"]).name, Path(e["includes"]).name) for e in report["references"]}
        self.assertTrue({("interaction_ticket.h", "interaction_policy.h"),
                         ("alarm_end.cc", "interaction_ticket.h"),
                         ("touch_sensor.cc", "interaction_ticket.h"),
                         ("tools_wasm.cc", "interaction_policy.h")} <= edges)
        for edge in report["references"]:
            source = (checks.ROOT / edge["path"]).read_text(encoding="utf-8").splitlines()
            self.assertIn(Path(edge["includes"]).name, source[edge["line"] - 1])
        self.assertEqual([r["id"] for r in report["templates"] if r["runnable"]], ["timer", "alarm"])
        self.assertNotIn("cup-count", report["via_includes"])
        self.assertIn("timers", self.plan("interaction_ticket.h")["via_includes"])
        self.assertIn("device-memo", self.plan("clock_state.h")["modules"]["supporting"])

    def test_scenario_from_storage_interface_and_shared_widgets(self):
        report = self.plan("memo_store.h")
        self.assertEqual(report["scenarios"][0]["id"], "memo-capacity")
        self.assertIn("备忘录已满", report["scenarios"][0]["expectations"][0])
        self.assertIn("memo", report["via_includes"])
        shared = self.plan("tool_face.h")
        self.assertTrue({"timer", "alarm", "memo", "knock", "sip-counter"} <=
                        {row["id"] for row in shared["templates"] if row["files"]})

    def test_test_inputs_and_preview_do_not_claim_firmware_changes(self):
        report = self.plan("tests/cpp/memo_stubs/nvs.h")
        self.assertEqual(report["modules"]["supporting"], ["device-memo", "display-menu"])
        for key in ("capabilities", "references", "scenarios", "templates"):
            self.assertFalse(report[key])
        scripts = self.plan("scripts\\display-menu-memo-preview.js")["commands"]
        self.assertIn("python scripts/dev-module.py device-memo check --browser", scripts)
        self.assertIn("node tests/display-menu-layout-browser.cjs", scripts)
        self.assertIn("python scripts/dev-module.py display-menu preview --firmware", scripts)

    def test_union_keeps_new_files_separate_and_deduplicates_checks(self):
        report = self.plan("touch_sensor.cc", "touch_sensor.cc", "memo_store.cc", "new/touch_sensor.cc")
        self.assertEqual(len(report["registrations"]), 2)
        self.assertEqual(report["unmapped"], ["new/touch_sensor.cc"])
        self.assertEqual(len(report["commands"]), len(set(report["commands"])))
        self.assertEqual(report["capabilities"], ["memo", "touch"])
        self.assertEqual(self.index.analyze([])["commands"], [])
        for bad in ("../outside", "D:\\test", "nvs.h", ""):
            with self.assertRaises(ValueError):
                self.index.resolve(bad)
        with self.assertRaises(ValueError):
            self.index.for_capability("missing")

    def test_agent_and_guide_changes_offer_host_checks_separate_from_firmware(self):
        plan = self.plan("scripts/dev_impact.py", "scripts/esp-design-impact.js", "DEVELOPMENT.md")
        self.assertFalse(plan["capabilities"])
        self.assertFalse(plan["unmapped"])
        self.assertEqual([h["id"] for h in plan["host_checks"]], ["agent-index", "esp-design", "publication"])
        self.assertEqual(plan["commands"][0], "python -m unittest tests.test_dev_module_checks tests.test_dev_task tests.test_esp_design")
        self.assertIn("node tests/esp-design-browser.cjs", plan["commands"])
        self.assertIn("python scripts/build-publication-20261227.py --check", plan["commands"])
        self.assertFalse(any("dev-module.py" in c for c in plan["commands"]))
        self.assertIn("python scripts/dev-module.py daily-interaction check",
                      self.plan("scripts/dev_impact.py", "touch_sensor.cc")["commands"])

    def test_quoted_include_resolution_ignores_comments_ambiguous_suffixes_and_cycles(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        files = {"a/f.h": '#include "g.h"', "a/g.h": '#include "f.h"', "b/f.h": "",
                 "c.cc": '/*\n#include "g.h"\n*/\n#include "f.h"\n// #include "g.h"\n# include "a/f.h"\n'}
        for path, content in files.items():
            (root / path).parent.mkdir(exist_ok=True)
            (root / path).write_text(content, encoding="utf-8")
        self.assertEqual(reverse_includes(root, files)["a/f.h"], [("a/g.h", 1), ("c.cc", 6)])
        module = {"sources": {str(i): p for i, p in enumerate([*files, "gone.h"])},
                  "interfaces": {}, "check": []}
        index = ImpactIndex({"demo": module}, {"capabilities": [], "templates": []}, root)
        report = index.analyze(["a/g.h", "gone.h"])
        self.assertEqual([e["path"] for e in report["references"]], ["a/f.h", "c.cc"])
        self.assertEqual(report["missing"], ["gone.h"])

    def test_git_query_includes_staged_unstaged_deleted_renamed_and_new_paths(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))

        def git(*args):
            subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)

        git("init", "-q")
        for name in ("staged", "unstaged", "old", "deleted"):
            (root / name).write_text(name)
        (root / ".gitignore").write_text("*.ignored\n")
        git("add", ".")
        git("-c", "user.name=DeskBot", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgSign=false", "commit", "-qm", "fixture")
        self.assertEqual(changed_paths(root=root), [])
        git("mv", "old", "renamed")
        (root / "deleted").unlink()
        for name in ("staged", "unstaged", "新 文件.cc", "skip.ignored"):
            (root / name).write_text("edit")
        git("add", "staged")
        self.assertEqual(changed_paths(root=root),
                         sorted(["staged", "unstaged", "deleted", "old", "renamed", "新 文件.cc"]))
        with self.assertRaisesRegex(ValueError, "Git"):
            changed_paths("--help", root)

    def test_cli_accepts_compound_queries_and_emits_a_plan(self):
        command = [checks.sys.executable, "-B", "-X", "utf8", "scripts/dev-impact.py", "--json"]
        for args, expected in [(["--capability", "touch"], self.index.for_capability("touch")),
                               (["--file", "interaction_policy.h", "--file", "clock_state.h"],
                                self.plan("interaction_policy.h", "clock_state.h"))]:
            result = subprocess.run(command + args, cwd=checks.ROOT, capture_output=True, check=True)
            self.assertEqual(json.loads(result.stdout), expected)
        bad = subprocess.run(command + ["--file", "../outside"], cwd=checks.ROOT, capture_output=True)
        self.assertEqual(bad.returncode, 2)
        self.assertNotIn(b"Traceback", bad.stderr)


if __name__ == "__main__":
    unittest.main()
