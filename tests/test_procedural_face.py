"""Check geometric rendering and the production role/display handoff."""
import importlib.util
import json
import subprocess
import sys
from tests.test_layered_runtime import LayeredRuntimeHarness, ROOT, BOARD
from scripts.motion_preview import motion_data


class ProceduralFaceTests(LayeredRuntimeHarness):
    extra_defines = ('-DDESKBOT_PROCEDURAL_FACE=1',)

    def test_motion_inputs_reproduce_the_generated_header(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/build-procedural-face.py'), '--check'],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_complete_motion_contract_drives_player_preview_and_base_actions(self):
        report = motion_data()
        source = report["data"]
        self.assertEqual(source["schema"], "deskbot.procedural_motion/v2")
        self.assertEqual(source["screen"], {"width": 360, "height": 360})
        self.assertEqual(len(source["semanticOrder"]), 29)
        self.assertEqual(len(source["clips"]), 19)
        self.assertEqual(len(source["aliases"]), 10)
        self.assertEqual(report["index"]["aliases"], source["aliases"])
        self.assertEqual(report["labels"]["sleepy"], "困倦")
        self.assertEqual(report["labels"]["tried"], "疲惫")
        self.assertEqual(source["aliases"]["sleepy"], "tried")
        self.assertEqual(source["lifecycle"]["transitionMs"], 360)
        self.assertEqual(len(report["actions"]), 18)
        self.assertTrue(report["input_sha256"])
        self.assertTrue(report["header_sha256"])

    def test_native_pixel_motion_and_redraw_suite(self):
        spec = importlib.util.spec_from_file_location('face_compiler', ROOT/'scripts/test-expression-e1-26-cpp.py')
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        compiler, kind = helper.find_compiler()
        exe = self.out/'procedural.exe'
        result = subprocess.run(compiler + (['c++'] if kind == 'zig-c++' else []) + [
            '-O2', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-UNDEBUG', '-DDESKBOT_FACE_RASTER=1',
            '-I', str(BOARD), str(ROOT/'tests/cpp/procedural_face_test.cc'), '-o', str(exe)],
            capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['semantics'], 29)
        self.assertEqual(report['switches'], 116)
        self.assertEqual(report['redraws'], 1856)
        self.assertEqual(report['interrupts'], 25)
        self.assertEqual(report['snapshot_bytes'], 0)

    def test_role_listening_menu_sleep_and_cancel(self):
        rows = self.run_player('idle,tick,listen-on,neutral,tick,owners:listening,tick,'
                               'menu-on,tick,menu-off,tick,owners:speaking,happy,tick,'
                               'cancel,tick,sleep-on,tick,sleep-off,tick,reset,configure,sad,tick')
        self.assertTrue(rows[0]['listen_mask'])
        self.assertGreater(rows[6]['cursor'], rows[4]['cursor'])
        self.assertFalse(rows[7]['playing'])
        self.assertTrue(rows[9]['playing'])
        self.assertEqual(rows[10]['dirty_pixels'], 360*360)
        self.assertFalse(rows[16]['playing'])
        self.assertTrue(rows[-1]['playing'])
        self.assertFalse(rows[-1]['failed'])

    def test_shared_tired_art_keeps_semantic_lifecycle(self):
        sleepy = self.run_player('sleepy,wait:5000,tick')
        tired = self.run_player('tried,wait:5000,tick')
        self.assertEqual(sleepy[-1]['phase'], 3)
        self.assertEqual(tired[-1]['phase'], 3)
        self.assertTrue(sleepy[-1]['playing'])
        self.assertTrue(tired[-1]['playing'])
