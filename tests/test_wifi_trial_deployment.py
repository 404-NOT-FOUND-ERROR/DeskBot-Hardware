"""Exercise the local pinned Wi-Fi trial with the actual App transport."""
from contextlib import redirect_stdout
import copy
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from protocol import airboat_role_deployment as paired
from protocol import studio_app_deployment as app
from protocol import device_link
from protocol.wifi_trial_deployment import ReviewedTrial, installed_pair
from protocol.storage_upper_experiment_esptool import Runner, _NORMAL_BOOT_MARKERS, parse_identity
from tests.test_studio_role_release_e3f9d import FakeRunner
from tests.test_studio_resource_adapter import FLASH_LOG, SECURITY_LOG
from tests.wifi_deployment_fixture import snapshot as synthetic_snapshot

ROOT = Path(__file__).resolve().parents[1]


class WifiDeploymentTests(unittest.TestCase):
    def setUp(self):
        guard = patch.object(Runner, 'run', side_effect=AssertionError('real process in offline test'))
        guard.start(); self.addCleanup(guard.stop)
        # The transport imports its interpreter when the adapter is constructed.
        # Keep the real process boundary blocked and use this test interpreter.
        python_path = patch('protocol.storage_upper_experiment_esptool.ESPYTHON', Path(sys.executable))
        python_path.start(); self.addCleanup(python_path.stop)
        (ROOT / 'tmp').mkdir(exist_ok=True)
        folder = tempfile.TemporaryDirectory(prefix='wifi-deploy-test-', dir=ROOT / 'tmp')
        self.addCleanup(folder.cleanup); self.folder = Path(folder.name)
        snapshot, original, candidate = synthetic_snapshot()
        elf = lambda image: image[32 + 144:32 + 176].hex()
        report = dict(edition='E3f-9d.5-touch-wifi', lab=False, effective_config_equal=True,
            protected_equal={'partition_table':True}, app=dict(bytes=len(candidate),sha256=app.sha(candidate)),
            app_elf_sha256=elf(candidate))
        profile = self.folder / 'profile'; build = profile / 'build'; build.mkdir(parents=True)
        (build / 'report.json').write_bytes(app.canonical(report))
        (build / 'xiaozhi.bin').write_bytes(candidate)
        self.pins = dict(edition=report['edition'], rollback_edition='synthetic-original',
            identity_sha256=parse_identity(FLASH_LOG, SECURITY_LOG).digest,
            original_bytes=len(original), original_sha256=app.sha(original),
            original_static_sha256=app.sha(snapshot[:0x9000]+snapshot[0xD000:]),
            candidate_bytes=len(candidate), candidate_sha256=app.sha(candidate),
            app_elf_sha256=elf(candidate), build_report_sha256=app.sha(app.canonical(report)),
            profile=profile.relative_to(ROOT).as_posix())
        self.reviewed = ReviewedTrial(ROOT, self.pins)
        self.plan = self.reviewed.prepare_plan(snapshot, self.reviewed.IDENTITY_SHA, candidate)
        app.persist(self.folder, self.plan)
        spec = importlib.util.spec_from_file_location('wifi_test_deployment', ROOT / 'scripts/deploy-wifi-trial.py')
        self.module = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.module)
        self.parent, self.device_type = self.module.configure(self.reviewed)
        plan, pins = self.plan, self.pins
        describe = self.parent.parent.entry.base.entry.parent.image_identity
        class NetworkRunner(FakeRunner):
            def boot_log(self):
                self.boots += 1
                candidate = app.sha(bytes(self.data[app.START:app.START + pins['candidate_bytes']])) == pins['candidate_sha256']
                image = bytes(self.data[app.START:app.START + (pins['candidate_bytes'] if candidate else pins['original_bytes'])])
                frames = []
                for index in range(4):
                    hello = copy.deepcopy(self.hello)
                    hello.update(sequence=index, uptime_ms=1105 + index * 10000, boot_id='boot-%032x' % self.boots)
                    hello['device_id'] = 'device-' + hashlib.sha256(b'deskbot-link-v1\0' + bytes.fromhex(self.mac.replace(':', ''))).digest()[:16].hex()
                    hello['firmware'].update(describe(image))
                    frames.append('I (%d) DeskBotLink: %s' % (hello['uptime_ms'], json.dumps(hello)))
                extra = ['DeskBotTouchWifi: ready'] if candidate else []
                if self.boots in self.fail_boots: extra.append('Guru Meditation')
                return '\n'.join((*_NORMAL_BOOT_MARKERS, 'USB input ready: /dev/secondary', *frames, *extra))
        # boot_log fills the boot, device and image fields from the fake Flash.
        hello = dict(schema=device_link.SCHEMA, message_type='hello', firmware=dict(edition='E3b'),
            hardware=dict(chip='esp32s3', board='esp_vocat', flash_bytes=app.FLASH, psram_bytes=16 * 1024 * 1024),
            capabilities=['device_identity'], transport='usb_console', controls_available=False, catalog_id=None,
            limits=dict(max_frame_bytes=device_link.MAX_FRAME_BYTES, hello_interval_ms=device_link.HELLO_INTERVAL_MS))
        self.runner = NetworkRunner(plan.snapshot, hello=hello)
        self.device = self.device_type(self.folder, self.reviewed.IDENTITY_SHA, self.plan)
        self.device.runner = self.runner

    def test_install_changes_only_app_and_verifies_worker(self):
        result = app.install(self.plan, self.device, app.Journal(self.folder, self.plan))
        self.assertEqual(result['result'], 'candidate_installed')
        self.assertEqual(self.runner.writes, [(app.START, self.plan.candidate)])
        end = app.START + len(self.plan.candidate)
        self.assertEqual(bytes(self.runner.data[:app.START]), self.plan.snapshot[:app.START])
        self.assertEqual(bytes(self.runner.data[end:]), self.plan.snapshot[end:])

    def test_sensor_experiment_and_csi_configuration_override_are_pinned(self):
        build_path = ROOT / self.pins['profile'] / 'build/report.json'
        baseline = json.loads(build_path.read_bytes())
        cases = (
            ({'sensor_lab': 'imu'}, True),
            ({'sensor_lab': 'csi', 'effective_config_overrides': {'ESP_WIFI_CSI_ENABLED': True}}, True),
            ({'sensor_lab': 'csi', 'effective_config_overrides': {}}, False),
            ({'sensor_lab': 'imu', 'effective_config_overrides': {'ESP_WIFI_CSI_ENABLED': True}}, False),
        )
        for changes, accepted in cases:
            report = baseline | changes
            raw = app.canonical(report)
            build_path.write_bytes(raw)
            self.pins['build_report_sha256'] = app.sha(raw)
            reviewed = ReviewedTrial(ROOT, self.pins)
            with self.subTest(changes=changes), patch.object(reviewed, 'reviewed_candidate', return_value=b'candidate'):
                if accepted:
                    evidence = reviewed.check_build_evidence()
                    self.assertEqual(evidence['sensor_lab'], changes['sensor_lab'])
                else:
                    with self.assertRaisesRegex(ValueError, 'wifi_trial_verified_build_required'):
                        reviewed.check_build_evidence()
        build_path.write_bytes(app.canonical(baseline))
        self.pins['build_report_sha256'] = app.sha(app.canonical(baseline))

    def invoke_install(self, *, display_lab, regression, defer_display=False):
        build = ROOT / self.pins['profile'] / 'build/report.json'
        report = json.loads(build.read_bytes())
        raw = app.canonical({**report, 'display_lab': display_lab, 'frame_timing': display_lab})
        build.write_bytes(raw)
        self.pins['build_report_sha256'] = app.sha(raw)
        (self.folder / 'wifi-pins.json').write_bytes(app.canonical(self.pins))
        base = self.parent.parent.entry.base
        output = io.StringIO()
        with (patch.object(self.module, 'inside', return_value=self.folder),
              patch.object(self.module, 'configure', return_value=(self.parent, self.device_type)),
              patch.object(base, 'validate_saved'),
              patch.object(base, 'MenuTestDevice', return_value=self.device),
              patch('scripts.display_menu_observation.run_install_regression', side_effect=regression),
              redirect_stdout(output)):
            arguments = ['install', '--run', 'e3c-live-20261206-wifi-test']
            if defer_display:
                arguments.append('--defer-display-check')
            status = self.module.main(arguments)
        return status, json.loads(output.getvalue())

    def test_ordinary_install_skips_display_regression(self):
        status, result = self.invoke_install(display_lab=False, regression=AssertionError('diagnostic touch'))
        self.assertEqual(status, 0)
        self.assertEqual(result['result'], 'candidate_installed')
        self.assertNotIn('display_regression', result)

    def test_task_can_defer_diagnostic_checks_until_after_reconnect(self):
        status, result = self.invoke_install(display_lab=True, defer_display=True,
                                            regression=AssertionError("inline regression"))
        self.assertEqual(status, 0)
        self.assertEqual(result["result"], "candidate_installed")
        self.assertNotIn("display_regression", result)

    def test_diagnostic_regression_runs_after_commit_and_can_fail_independently(self):
        def fail_regression(folder, *, plan_id, hello, require_install_boot, frame_timing, suite):
            self.assertEqual(suite, 'basic')
            self.assertEqual((folder, plan_id), (self.folder, self.plan.id))
            self.assertTrue(require_install_boot)
            self.assertTrue(frame_timing)
            state = app.Journal(folder, self.plan).load()
            receipt = json.loads((folder / 'install-result.json').read_bytes())
            self.assertEqual((state['phase'], receipt['result']), ('installed', 'candidate_installed'))
            self.assertEqual(hello, state['boot']['hello'])
            return dict(result='failed', reason='home_refresh_unconfirmed', report='display-regression/report.json')

        status, result = self.invoke_install(display_lab=True, regression=fail_regression)
        self.assertEqual(status, 1)
        self.assertEqual(result['result'], 'candidate_installed')
        self.assertEqual(result['display_regression']['reason'], 'home_refresh_unconfirmed')
        self.assertEqual(self.runner.writes, [(app.START, self.plan.candidate)])
        self.assertEqual(app.Journal(self.folder, self.plan).load()['phase'], 'installed')

    def test_display_regression_requires_committed_installation(self):
        app.Journal(self.folder, self.plan).save('candidate_verified')
        with patch('scripts.display_menu_observation.run_install_regression') as regression:
            with self.assertRaisesRegex(ValueError, 'verified_installed_candidate_required'):
                self.module.verify_display(self.folder, self.reviewed, dict(frame_timing=True), require_install_boot=True)
        regression.assert_not_called()

    def test_tools_suite_rejects_an_older_build_before_accessing_the_device(self):
        with patch('scripts.display_menu_observation.run_install_regression') as regression:
            with self.assertRaisesRegex(ValueError, 'requires a diagnostic build'):
                self.module.verify_display(self.folder, self.reviewed, dict(frame_timing=True),
                                           require_install_boot=False, suite='tools')
        regression.assert_not_called()

    def test_failed_boot_restores_same_run_app(self):
        self.runner.fail_boots.add(1)
        with self.assertRaises(ValueError): app.install(self.plan, self.device, app.Journal(self.folder, self.plan))
        self.assertEqual(bytes(self.runner.data), self.plan.snapshot)
        self.assertEqual(app.Journal(self.folder, self.plan).load()['phase'], 'restored')

    def test_combined_worker_requires_its_own_boot_marker(self):
        for edition in ('E3f-9d.6-body-wifi', 'E3f-9d.7-network-settings'):
            self.pins['edition'] = edition
            reviewed = ReviewedTrial(ROOT, self.pins)
            log = self.runner.boot_log()
            with self.subTest(edition=edition), patch('protocol.wifi_trial_deployment.display.check_display_boot') as check_display:
                with self.assertRaisesRegex(ValueError, 'wifi_trial_worker_not_started'):
                    reviewed.check_display_boot(log + '\nDeskBotExprWifi: ready')
                reviewed.check_display_boot(log + '\nDeskBotBodyWifi: ready')
                self.assertEqual(check_display.call_count, 2)

    def test_combined_build_requires_both_features_in_one_worker(self):
        report = json.loads((ROOT / self.pins['profile'] / 'build/report.json').read_bytes())
        report.update(edition='E3f-9d.6-body-wifi', network_workers=1, worker_stack_bytes=6144,
                      features=['wifi_expression', 'wifi_head_touch'])
        pins = {**self.pins, 'edition': report['edition'], 'profile': '.'}
        build = self.folder / 'build'; build.mkdir()
        for count, valid in ((1, True), (2, False)):
            report['network_workers'] = count
            raw = json.dumps(report).encode()
            (build / 'report.json').write_bytes(raw)
            pins['build_report_sha256'] = app.sha(raw)
            reviewed = ReviewedTrial(self.folder, pins)
            with patch.object(reviewed, 'reviewed_candidate', return_value=b'candidate'):
                if valid:
                    self.assertEqual(reviewed.check_build_evidence()['image'], b'candidate')
                else:
                    with self.assertRaisesRegex(ValueError, 'combined_wifi_single_worker_required'):
                        reviewed.check_build_evidence()

    def test_recovery_needs_no_candidate_or_build(self):
        (self.folder / 'candidate-app.bin').unlink()
        recovery = self.reviewed.check_plan(app.load_recovery(self.folder), candidate=False)
        device = self.device_type(self.folder, self.reviewed.IDENTITY_SHA, recovery); device.runner = self.runner
        journal = app.Journal(self.folder, recovery); journal.save('restore_required')
        self.runner.data[app.START:app.START + 32] = b'\0' * 32
        with patch.object(self.reviewed, 'check_build_evidence', side_effect=AssertionError('build needed')):
            app.recover(recovery, device, journal)
        self.assertEqual(bytes(self.runner.data), self.plan.snapshot)

    def test_network_settings_build_requires_persistence_and_session_sources(self):
        report = json.loads((ROOT / self.pins['profile'] / 'build/report.json').read_bytes())
        report.update(edition='E3f-9d.7-network-settings', network_workers=1, worker_stack_bytes=6144,
            features=['wifi_expression', 'wifi_head_touch'], network_settings=True, nvs_namespace='deskbot_net',
            source_sha256={'main/boards/esp_vocat/' + name: 'a' * 64 for name in
                ('body_network_config.h', 'body_network_config.inc', 'studio_usb_session.h', 'studio_usb_diagnostic.cc')})
        pins = {**self.pins, 'edition': report['edition'], 'profile': '.'}
        build = self.folder / 'build'; build.mkdir()
        for change in ({}, {'network_settings': False}, {'nvs_namespace': 'wrong'}, {'source_sha256': {}}):
            changed = {**report, **change}
            raw = json.dumps(changed).encode()
            (build / 'report.json').write_bytes(raw)
            pins['build_report_sha256'] = app.sha(raw)
            reviewed = ReviewedTrial(self.folder, pins)
            with self.subTest(change=change), patch.object(reviewed, 'reviewed_candidate', return_value=b'candidate'):
                if not change:
                    self.assertEqual(reviewed.check_build_evidence()['image'], b'candidate')
                else:
                    with self.assertRaisesRegex(ValueError, 'persisted_network_settings_build_required'):
                        reviewed.check_build_evidence()

    def test_static_change_is_rejected_and_nvs_can_refresh(self):
        raw = bytearray(self.plan.snapshot); raw[0x9000] ^= 1
        self.reviewed.check_current(bytes(raw))
        raw[0x1000000] ^= 1
        with self.assertRaises(ValueError): self.reviewed.check_current(bytes(raw))

    def test_paired_reference_requires_installed_assets_and_unpadded_app(self):
        snapshot, image = self.plan.snapshot, self.plan.image
        resources = b'\xa5' * paired.SIZE
        paired_pins = dict(self.pins, identity_sha256=paired.IDENTITY, original_app_elf_sha256='c' * 64)
        plan = paired.prepare(snapshot, image, resources, paired_pins, {
            'image_sha256': app.sha(resources),
            'download_sha256': {'deskbot-roles.json': 'b' * 64},
        })
        folder = self.folder / 'paired'; folder.mkdir()
        app_target = plan['targets'][0]
        payload = image + snapshot[app.START + len(image):app.START + app_target['bytes']]
        for name, raw in {
            'plan.json': app.canonical(plan),
            'snapshot-32m.bin': snapshot,
            'candidate-app.bin': payload,
            'candidate-assets.bin': resources,
            'pins.json': app.canonical(paired_pins),
        }.items():
            (folder / name).write_bytes(raw)
        state = dict(phase='installed', readback_equal=True, outside_targets_equal=True,
                     nvs_equal=True, boot_verified=True, plan_sha256=app.sha(app.canonical(plan)))
        (folder / 'state.json').write_bytes(app.canonical(state))
        baseline, original, identity, graph = installed_pair(folder)
        self.assertEqual(original, image)
        self.assertEqual(identity, paired.IDENTITY)
        self.assertEqual(graph, 'b' * 64)
        self.assertEqual(baseline[paired.START:paired.START + paired.SIZE], resources)
        (folder / 'candidate-assets.bin').write_bytes(b'x')
        with self.assertRaisesRegex(ValueError, 'installation_payload_changed'):
            installed_pair(folder)

    def test_preflight_failure_can_restart_baseline_without_plan(self):
        device = self.device_type(self.folder, self.reviewed.IDENTITY_SHA)
        device.runner = self.runner; device.identity()
        with patch.object(self.reviewed, 'load_reference', return_value={'snapshot': self.plan.snapshot}):
            self.assertTrue(device.boot(False)['firmware_matches_candidate'])

if __name__ == '__main__': unittest.main()
