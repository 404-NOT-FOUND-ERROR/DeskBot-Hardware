"""Check geometric rendering and the production role/display handoff."""
import importlib.util
import hashlib
import os
import json
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from tests.test_layered_runtime import LayeredRuntimeHarness, ROOT, BOARD
from scripts.motion_preview import motion_build_fingerprint, motion_data


class ProceduralFaceTests(LayeredRuntimeHarness):
    extra_defines = ('-DDESKBOT_PROCEDURAL_FACE=1',)

    @classmethod
    def setUpClass(cls):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        super().setUpClass()

    def test_motion_inputs_reproduce_the_generated_header(self):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/build-procedural-face.py'), '--check'],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_complete_motion_contract_drives_player_preview_and_base_actions(self):
        report = motion_data()
        source = report["data"]
        self.assertEqual(source["schema"], "deskbot.procedural_motion/v3")
        self.assertEqual(source["screen"], {"width": 360, "height": 360})
        self.assertEqual(len(source["semanticOrder"]), 29)
        self.assertEqual(len(source["clips"]), 27)
        self.assertEqual(len(source["aliases"]), 2)
        self.assertEqual(report["index"]["aliases"], source["aliases"])
        self.assertEqual(report["labels"]["sleepy"], "困倦")
        self.assertEqual(report["labels"]["tried"], "疲惫")
        self.assertEqual(source["aliases"]["sleepy"], "tried")
        self.assertEqual(source["lifecycle"]["transitionMs"], 360)
        self.assertEqual(len(report["actions"]), 18)
        self.assertTrue(report["input_sha256"])
        self.assertTrue(report["header_sha256"])

    def test_both_character_motion_tables_keep_the_shared_contract(self):
        themes = ROOT / 'assets/procedural-face/themes'
        cowboy = json.loads((themes / 'cowboy.json').read_text(encoding='utf-8'))
        vampire = json.loads((themes / 'vampire.json').read_text(encoding='utf-8'))
        default = json.loads((ROOT / 'assets/procedural-face/motion.json').read_text(encoding='utf-8'))
        self.assertEqual(default, cowboy)
        for expected_role, data in (('cowboy', cowboy), ('vampire', vampire)):
            self.assertEqual(data['character'], expected_role)
            self.assertEqual(data['schema'], 'deskbot.procedural_motion/v3')
            self.assertEqual(data['screen'], {'width': 360, 'height': 360})
            self.assertEqual(len(data['semanticOrder']), 29)
            self.assertEqual(len(data['clips']), 27)
            self.assertEqual(len(data['aliases']), 2)
            self.assertEqual(data['aliases'], {'neutral': 'idle', 'sleepy': 'tried'})
            self.assertTrue(all('features' in pose for clip in data['clips'].values()
                                for _, pose in clip['keys']))

    def test_role_mirror_reverses_the_complete_character_and_is_involutive(self):
        generator = runpy.run_path(str(ROOT/'scripts/build-procedural-face.py'))

        def assert_pose_close(actual, expected):
            if isinstance(expected, dict):
                self.assertEqual(actual.keys(), expected.keys())
                for key in expected:
                    assert_pose_close(actual[key], expected[key])
            elif isinstance(expected, list):
                self.assertEqual(len(actual), len(expected))
                for left, right in zip(actual, expected):
                    assert_pose_close(left, right)
            elif isinstance(expected, (int, float)):
                self.assertAlmostEqual(actual, expected, places=8)
            else:
                self.assertEqual(actual, expected)

        for theme in ('cowboy','vampire'):
            data = json.loads((ROOT/f'assets/procedural-face/themes/{theme}.json').read_bytes())
            pose = data['clips']['funny']['keys'][-2][1]
            flipped = generator['mirrored'](pose)
            assert_pose_close(generator['mirrored'](flipped), pose)
            self.assertEqual(flipped['features']['x'], 360-pose['features']['x'])
            self.assertEqual(flipped['features']['angle'], -pose['features']['angle'])
            self.assertEqual(flipped['features']['propX'], 360-pose['features']['propX'])
            self.assertEqual(flipped['features']['whiskerL'], pose['features']['whiskerR'])
            self.assertEqual(flipped['features']['whiskerR'], pose['features']['whiskerL'])
            self.assertEqual(flipped['features']['propAngle'], -pose['features']['propAngle'])
            self.assertEqual(flipped['eyes'][0]['x'], 360-pose['eyes'][1]['x'])
            self.assertEqual(flipped['eyes'][0]['px'], -pose['eyes'][1]['px'])
            self.assertEqual(flipped['eyes'][0]['tilt'], -pose['eyes'][1]['tilt'])

    def test_character_generation_emits_a_stable_role_identity(self):
        generator = runpy.run_path(str(ROOT/'scripts/build-procedural-face.py'))
        for theme in ('cowboy','vampire'):
            data = json.loads((ROOT/f'assets/procedural-face/themes/{theme}.json').read_bytes())
            generated = generator['generate'](data)
            self.assertIn(f'#define DESKBOT_CHARACTER_ID "deskbot.{theme}"', generated)
            self.assertIn(f'#define DESKBOT_IS_VAMPIRE {int(theme == "vampire")}', generated)

    def test_character_build_fingerprint_binds_theme_table_and_firmware_renderer(self):
        with tempfile.TemporaryDirectory(prefix='deskbot-face-fingerprint-', dir=ROOT/'tmp') as temporary:
            folder = Path(temporary)
            compiler, wasm = folder/'zig.exe', folder/'cowboy.wasm'
            compiler.write_bytes(b'zig fingerprint test compiler')
            wasm.write_bytes(b'\\x00asm fingerprint test artifact')
            fingerprint = motion_build_fingerprint(
                'cowboy', ROOT/'assets/procedural-face/themes/cowboy.json',
                ROOT/'scripts/build-procedural-face.py', BOARD/'studio_procedural_motion.h', wasm, compiler)
            repeated = motion_build_fingerprint(
                'cowboy', ROOT/'assets/procedural-face/themes/cowboy.json',
                ROOT/'scripts/build-procedural-face.py', BOARD/'studio_procedural_motion.h', wasm, compiler)
            self.assertEqual(fingerprint, repeated)
            self.assertEqual(fingerprint['character_id'], 'deskbot.cowboy')
            self.assertEqual(len(fingerprint['sha256']), 64)
            components = fingerprint['components']
            self.assertEqual(components['motion_source']['sha256'], hashlib.sha256(
                (ROOT/'assets/procedural-face/themes/cowboy.json').read_bytes()).hexdigest())
            self.assertEqual(components['compiled_action_table']['sha256'], hashlib.sha256(
                (BOARD/'studio_procedural_motion.h').read_bytes()).hexdigest())
            self.assertIn('pose_player', components['production_render_sources'])
            self.assertIn('character_raster', components['production_render_sources'])
            self.assertEqual(components['production_render_sources']['character_raster']['sha256'],
                             hashlib.sha256((BOARD/'character_raster.inc').read_bytes()).hexdigest())

    def test_bilingual_dual_character_preview_matches_pose_tables_and_speech_player(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'Node.js is required to check the exported character players')
        result = subprocess.run([node, str(ROOT/'tests/round-face-characters.cjs')], cwd=ROOT,
                                env={**os.environ, 'DESKBOT_PYTHON': sys.executable},
                                capture_output=True, text=True, timeout=180)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('frames, max radius', result.stdout)

    def test_speaker_pcm_drives_the_face_mouth_on_its_render_clock(self):
        audio = (ROOT/'firmware/body/main/audio/audio_service.cc').read_text(encoding='utf-8')
        output = audio.index('codec_->OutputData(task->pcm);')
        publish = audio.index('deskbot_role::PublishSpeechSamples(task->pcm.data()')
        self.assertGreater(publish, output)
        raster = (BOARD/'studio_face_raster.inc').read_text(encoding='utf-8')
        self.assertIn('voice_mouth_.Advance(speech,fresh_speech,elapsed)', raster)
        self.assertIn('&ink_[back]', raster)
        fallback = (BOARD/'studio_layered_runtime.inc').read_text(encoding='utf-8')
        self.assertIn('face.voice_mouth.Advance(speech,fresh_speech,elapsed)', fallback)
        self.assertLess(fallback.index('previous_ink=face.raster.FrontInk()'), fallback.index('face.raster.Promote('))
        self.assertLess(fallback.index('face.raster.Promote('), fallback.index('ClipDamage(previous_ink'))
        self.assertIn('!face.full_damage && std::equal(previous.color', fallback)

    def test_vampire_theme_native_pixel_motion_and_redraw_suite(self):
        spec = importlib.util.spec_from_file_location('face_compiler', ROOT/'scripts/test-expression-e1-26-cpp.py')
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        compiler, kind = helper.find_compiler()
        with tempfile.TemporaryDirectory(prefix='deskbot-vampire-face-', dir=ROOT/'tmp') as temporary:
            # A staged ESP-IDF component has no access to the repository's scripts directory.
            board = Path(temporary) / 'main/boards/esp_vocat'
            board.mkdir(parents=True)
            for name in ('studio_layered_face.h', 'studio_layered_face.inc', 'studio_live_gaze.h',
                         'studio_procedural_face.h', 'studio_procedural_face.inc', 'studio_voice_mouth.h',
                         'character_raster.inc'):
                shutil.copyfile(BOARD / name, board / name)
            generated = board / 'studio_procedural_motion.h'
            result = subprocess.run([sys.executable, str(ROOT/'scripts/build-procedural-face.py'),
                                     '--input', str(ROOT/'assets/procedural-face/themes/vampire.json'),
                                     '--output', str(generated)], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('#define DESKBOT_IS_VAMPIRE 1', generated.read_text(encoding='utf-8'))
            exe = board / 'vampire-procedural.exe'
            result = subprocess.run(compiler + (['c++'] if kind == 'zig-c++' else []) + [
                '-O2', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-UNDEBUG', '-DDESKBOT_FACE_RASTER=1',
                '-I', str(board), str(ROOT/'tests/cpp/procedural_face_test.cc'), '-o', str(exe)],
                capture_output=True, text=True, timeout=180)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['semantics'], 29)
            self.assertEqual(report['snapshot_bytes'], 0)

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
