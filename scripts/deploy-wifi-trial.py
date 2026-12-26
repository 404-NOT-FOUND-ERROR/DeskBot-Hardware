"""Install/recover a pinned private-network App using the accepted COM4 transaction."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from protocol import studio_app_deployment as tx
from protocol.device_link import validate_hello
from protocol.wifi_trial_deployment import ReviewedTrial, pin


def inside(path):
    path = path.resolve()
    if path.is_symlink() or not path.is_relative_to((ROOT / 'tmp').resolve()):
        raise ValueError('trial_files_must_be_inside_workspace_tmp')
    return path


def configure(reviewed):
    spec = importlib.util.spec_from_file_location('wifi_app_transport', ROOT / 'scripts/deploy-display-clock-e3f9d3.py')
    parent = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parent)
    for module in (parent, parent.parent, parent.parent.entry, parent.parent.entry.base, parent.parent.entry.base.entry):
        module.reviewed = reviewed
    parent.parent.entry.base.entry.ROLLBACK_TARGET = reviewed.ROLLBACK_TARGET
    class TrialDevice(parent.DisplayDevice):
        def check_recovery(self, plan, phase):
            self.identity()
            if phase in ("installed", "candidate_verified", "restored"):
                expected = "rollback_sha256" if phase == "restored" else "write_payload_sha256"
                if tx.sha(self.read_app(len(plan.rollback))) != plan.metadata[expected]:
                    raise ValueError("当前 App 与回退点不匹配，请打开最近一次装机任务")
            # Check the static region, including DFM1, before touching the App.
            end = tx.START + len(plan.rollback)
            path = self._new_path("payloads", "recovery-static.bin")
            tx.write_new(path, plan.snapshot[end:])
            output = self._invoke("recovery-static", ("verify_flash", "--flash_mode", "keep",
                "--flash_size", "keep", "--flash_freq", "keep", hex(end), str(path)))
            if output.count("-- verify OK (digest matched)") != 1:
                raise ValueError("回退点的配套资源与 Flash 不一致")
            prefix = self._capture("before-restore", 0, tx.START)
            if prefix[:0x9000] != plan.snapshot[:0x9000] or prefix[0xD000:] != plan.snapshot[0xD000:tx.START]:
                raise ValueError("回退点与当前启动区不一致")
            self._before_restore = prefix[0x9000:0xD000]

        def verify_image(self, payload, *, allow_runtime_nvs):
            facts = super().verify_image(payload, allow_runtime_nvs=allow_runtime_nvs)
            if hasattr(self, "_before_restore") and payload == self.deployment_plan.rollback:
                if self._capture("after-restore", 0x9000, 0x4000) != self._before_restore:
                    raise ValueError("恢复前后的运行存档不一致")
                facts["runtime_nvs_preserved"] = True
            return facts

        def boot(self, candidate):
            if self.deployment_plan is not None:
                return super().boot(candidate)
            # A read-only preflight can fail before a new plan exists. Start
            # and verify the retained current App in that case.
            reference = reviewed.load_reference()['snapshot']
            image = reference[tx.START:tx.START + reviewed.ORIGINAL_SIZE]
            log = self._serial('preflight-baseline-boot', 45)
            return parent.parent.entry.base.entry.parent.inspect_boot(log, image, self._identity.mac,
                                                                       identity_required=True)
    parent.parent.entry.base.MenuTestDevice = TrialDevice
    return parent, TrialDevice


def verify_display(folder, reviewed, build, *, require_install_boot, suite='basic',
                   focus=None, expected_boot=None):
    from scripts.display_menu_observation import run_install_regression

    if suite in ('tools', 'latency') and not build.get('display_tools'):
        raise ValueError('tools regression requires a diagnostic build with the tools suite')
    if suite == 'latency' and not build.get('display_presentation_timing'):
        raise ValueError('latency regression requires a diagnostic build with LCD presentation timing')
    plan = reviewed.check_plan(tx.load(folder))
    state = tx.Journal(folder, plan).load()
    if not state or state['phase'] != 'installed':
        raise ValueError('verified_installed_candidate_required')
    receipt = json.loads((folder / 'install-result.json').read_bytes())
    readback, boot = receipt.get('readback', {}), receipt.get('boot', {})
    hello = validate_hello(boot.get('hello'))
    if (receipt.get('result') != 'candidate_installed'
            or state.get('readback') != readback or state.get('boot') != boot
            or any(readback.get(key) is not True for key in
                   ('app_byte_equal', 'static_outside_app_equal', 'nvs_equal'))
            or readback.get('app_sha256') != plan.metadata['write_payload_sha256']
            or boot.get('firmware_matches_candidate') is not True or boot.get('hardware_matches_target') is not True
            or hello['firmware']['app_elf_sha256'] != reviewed.pins['app_elf_sha256']):
        raise ValueError('verified_installed_candidate_required')
    options = {}
    if focus is not None:
        options["focus"] = focus
    if expected_boot is not None:
        options["expected_boot"] = expected_boot
    return run_install_regression(folder, plan_id=plan.id, hello=hello, require_install_boot=require_install_boot,
                                  frame_timing=build['frame_timing'], suite=suite, **options)


def run(args):
    if not re.fullmatch(r'e3c-live-[0-9]{8}-wifi-[a-z0-9-]{1,24}', args.run):
        raise ValueError('invalid_wifi_trial_run_label')
    folder = inside(ROOT / 'tmp' / args.run)
    if args.phase == 'prepare':
        if folder.exists():
            raise FileExistsError('use_a_fresh_trial_run')
        if not args.profile or not args.baseline_run or not args.rollback_edition:
            raise ValueError('prepare_requires_profile_and_installed_baseline')
        profile = inside(ROOT / args.profile).relative_to(ROOT)
        baseline = inside(ROOT / 'tmp' / args.baseline_run).relative_to(ROOT)
        pins = pin(ROOT, profile, baseline, args.rollback_edition, paired_baseline=args.paired_baseline)
    else:
        if args.profile or args.baseline_run or args.rollback_edition or args.paired_baseline:
            raise ValueError('saved_pins_required_after_prepare')
        source = inside(ROOT / 'tmp' / args.from_run) if args.phase == 'prepare-live' else folder
        pins = json.loads((source / 'wifi-pins.json').read_bytes())
    reviewed = ReviewedTrial(ROOT, pins)
    if args.phase in ('install', 'verify-display'):
        build = reviewed.check_build_evidence()
    if args.phase == 'verify-display':
        if not build['display_lab']:
            raise ValueError('display regression requires a --display-lab build')
        return dict(phase='verify-display', display_regression=verify_display(
            folder, reviewed, build, require_install_boot=False, suite=args.suite or 'basic'))
    parent, _ = configure(reviewed)
    source = inside(ROOT / 'tmp' / args.from_run) if args.from_run else None
    result = parent.parent.entry.base.run(args.phase, folder, source=source)
    if args.phase in ('prepare', 'prepare-live'):
        tx.write_new(folder / 'wifi-pins.json', tx.canonical(pins))
    summary = {key: value for key, value in result.items() if key in
               ('phase', 'result', 'edition', 'plan_id', 'erase_bytes', 'hardware_accessed', 'hardware_acceptance')}
    if (args.phase == 'install' and result.get('result') == 'candidate_installed' and build['display_lab']
            and not getattr(args, 'defer_display_check', False)):
        summary['display_regression'] = verify_display(folder, reviewed, build, require_install_boot=True)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'check', 'prepare-live', 'install', 'recover', 'verify-display'))
    parser.add_argument('--run', required=True)
    parser.add_argument('--from-run')
    parser.add_argument('--profile')
    parser.add_argument('--baseline-run')
    parser.add_argument('--rollback-edition')
    parser.add_argument('--paired-baseline', action='store_true',
                        help='use a verified layered App/resource run as the App-only rollback reference')
    parser.add_argument('--suite', choices=('basic', 'tools', 'latency'),
                        help='display regression suite for verify-display')
    parser.add_argument('--defer-display-check', action='store_true',
                        help='leave diagnostic display checks to the task after reconnect')
    arguments = parser.parse_args(argv)
    if arguments.suite and arguments.phase != 'verify-display':
        parser.error('--suite applies to verify-display')
    if arguments.defer_display_check and arguments.phase != 'install':
        parser.error('--defer-display-check applies to install')
    if (arguments.phase == 'prepare-live') != bool(arguments.from_run):
        parser.error('prepare-live requires --from-run')
    result = run(arguments)
    print(json.dumps(result), flush=True)
    return int('display_regression' in result and result['display_regression']['result'] != 'passed')


if __name__ == '__main__':
    raise SystemExit(main())
