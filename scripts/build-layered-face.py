"""Build the pinned native-resolution layered role without device access."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from protocol.layered_face import build,package,CONTINUITY_SOURCE,CONTINUITY_SHA

if __name__ == '__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--output',type=Path)
    cli.add_argument('--mirror',type=Path,help='Optional semantic -> boolean JSON overrides')
    cli.add_argument('--continuity',action='store_true',help='Build the pinned local 20261123 master')
    cli.add_argument('--source', type=Path, help='Directory containing the AFM and manifest')
    cli.add_argument('--afm-sha256')
    cli.add_argument('--manifest-sha256')
    cli.add_argument('--baseline-package', type=Path, help='Current resource package for reusing the installed App')
    cli.add_argument('--baseline-run', type=Path, help='Verified App-only or paired installation receipt')
    cli.add_argument('--workbench-root', type=Path, help='Also register the result in this expression project directory')
    cli.add_argument('--project-name', help='Workbench name for the new expression pack')
    cli.add_argument('--image-python-packages', type=Path,
        default=Path(os.environ['LOCALAPPDATA'])/'DeskBot/expression-runtime/site-packages'
        if 'LOCALAPPDATA' in os.environ else None)
    args=cli.parse_args()
    if args.image_python_packages and args.image_python_packages.is_dir():
        sys.path.insert(0,str(args.image_python_packages.resolve()))
    if bool(args.baseline_package) != bool(args.baseline_run) or args.baseline_run and not args.source:
        cli.error('an installed pair requires --source, --baseline-package and --baseline-run')
    if (bool(args.workbench_root) != bool(args.project_name)
            or args.workbench_root and not args.baseline_run):
        cli.error('workbench registration requires --workbench-root, --project-name and an installed pair')
    if args.source:
        if args.continuity or not all((args.afm_sha256, args.manifest_sha256, args.output)):
            cli.error('--source requires both SHA-256 values and a separate --output')
        if args.output.exists():
            cli.error('--source requires a new output directory')
        source = dict(source=args.source, expected_sha=args.afm_sha256.lower(),
                      expected_manifest_sha=args.manifest_sha256.lower())
    elif args.afm_sha256 or args.manifest_sha256:
        cli.error('explicit source digests require --source')
    else:
        source = dict(source=CONTINUITY_SOURCE, expected_sha=CONTINUITY_SHA) if args.continuity else {}
    args.output=args.output or ROOT/('artifacts/layered-face-20261124-r8' if args.continuity else 'artifacts/layered-face-20261122')
    binary,report=build(**source,
        mirror=json.loads(args.mirror.read_bytes()) if args.mirror else None)
    from protocol.expression_pipeline import LABELS
    if args.baseline_run:
        from protocol.airboat_role_deployment import START, SIZE
        from protocol.expression_pipeline import ALIASES, repack, unpack
        from protocol.layered_face import sha
        from protocol.expression_pipeline_install import installed_elf
        from protocol.wifi_trial_deployment import installed_pair
        snapshot, app, _, graph = installed_pair(args.baseline_run)
        base = args.baseline_package
        if ((base/'assets-8m.bin').read_bytes() != snapshot[START:START+SIZE]
                or sha((base/'deskbot-roles.json').read_bytes()) != graph):
            raise ValueError('resource_baseline_differs_from_installation')
        _, clips, _ = unpack(binary)
        if clips.keys() != LABELS.keys() or report['aliases'] != ALIASES:
            raise ValueError('AFM must retain the DeskBot semantics and visual aliases')
        files, report = repack(base, binary, None, None, source_report=report)
        files['xiaozhi.bin'] = app
        report.update(app_sha256=sha(app), app_elf_sha256=installed_elf(args.baseline_run), app_bytes=len(app))
    else:
        files,report=package(binary,report)
        report['face_background_curve'] = 'rgb-eased'
    args.output.mkdir(parents=True,exist_ok=True)
    for name,raw in files.items(): (args.output/name).write_bytes(raw)
    if args.source:
        from protocol.expression_pipeline_native import validate
        validate(args.output/'face-motion.dfm')
    (args.output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    template=(ROOT/'scripts/layered-face-preview.html').read_text(encoding='utf-8')
    (args.output/'index.html').write_text(template.replace('__DFM_BASE64__',base64.b64encode(binary).decode())
        .replace('__BUILD_REPORT__',json.dumps(report,ensure_ascii=False)).replace('__LABELS__',json.dumps(LABELS,ensure_ascii=False)),encoding='utf-8')
    (args.output/'preview.js').write_bytes((ROOT/'scripts/layered-face-preview.js').read_bytes())
    (args.output/'device.js').write_bytes((ROOT/'scripts/layered-face-device.js').read_bytes())
    result={k:report[k] for k in ('binary_bytes','package_bytes','partition_free_bytes','sprites','semantics')}
    if args.workbench_root:
        from protocol.expression_pipeline import ExpressionProjects
        store=ExpressionProjects(args.workbench_root, args.baseline_package, args.baseline_run)
        project=store.stage_pack(args.project_name, files, report, args.baseline_package, args.baseline_run)
        result['workbench_project']=project['id']
    print(json.dumps(result, ensure_ascii=False))
