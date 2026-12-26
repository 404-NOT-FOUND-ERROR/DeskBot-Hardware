#!/usr/bin/env python3
"""Discover, preview and verify a DeskBot firmware module."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

from build_log import ROOT, WORK, write_json
from dev_module_checks import check_registered, load_modules, module_files


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    modules = load_modules()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", nargs="?", choices=modules)
    parser.add_argument("action", nargs="?", default="show",
                        choices=("show", "check", "preview", "contract", "trace", "observe", "summarize", "compare"))
    parser.add_argument("--layout", type=Path, help="use an alternate layout for preview or contract")
    parser.add_argument("--output", type=Path, help="write the preview, contract, trace or report to this file")
    parser.add_argument("--scene", help="limit contract output to one tool scene")
    parser.add_argument("--object", help="limit contract output to one object within --scene")
    parser.add_argument("--scenario", help="select one registered interaction trace")
    parser.add_argument("--step", help="limit trace output to one step")
    parser.add_argument("--log", type=Path, help="replay a saved body console log")
    parser.add_argument("--base-log", type=Path, help="C61 log from the same isolated voice-turn trial")
    parser.add_argument("--firmware", action="store_true", help="preview the implemented UI from the firmware layout")
    parser.add_argument("--browser", action="store_true", help="include the module's browser regression")
    parser.add_argument("--port", help="body USB port for observe")
    parser.add_argument("--seconds", type=int, help="observe duration from 12 to 600 seconds")
    parser.add_argument("--app", help="expected App ELF SHA-256 for trace replay or device observation")
    parser.add_argument("--side", choices=("left", "right"),
                        help="physical speaker side for a daily-interaction observation")
    parser.add_argument("--display-report", type=Path, help="completed display regression for summarize or compare")
    parser.add_argument("--observation", type=Path, action="append", default=[],
                        help="include an additional observation from the display report's boot")
    parser.add_argument("--baseline-report", type=Path, help="completed baseline display regression for compare")
    parser.add_argument("--baseline-observation", type=Path, action="append", default=[],
                        help="include an additional baseline observation from the baseline report's boot")
    parser.add_argument("--touch", choices=("home-tap", "menu-open", "muyu-tap", "menu-back",
                                            "memo-open", "memo-back"),
                        help="send one touch on the diagnostic App")
    parser.add_argument("--budget", action="store_true", help="evaluate N32R16 tools budgets during compare")
    parser.add_argument("--require-budget", action="store_true", help="also exit nonzero unless all budgets pass")
    args = parser.parse_args()
    if (args.budget or args.require_budget) and args.action != "compare":
        parser.error("performance budgets apply to compare")
    if args.firmware and args.action != "preview":
        parser.error("--firmware applies to preview")
    if args.layout and args.action not in ("preview", "contract"):
        parser.error("--layout applies to preview and contract")
    if args.output and args.action not in ("preview", "contract", "trace", "summarize", "compare"):
        parser.error("--output applies to preview, contract, trace, summarize and compare")
    if (args.scene is not None or args.object is not None) and args.action != "contract":
        parser.error("--scene and --object apply to contract")
    if any(value is not None for value in (args.scenario, args.step, args.log, args.base_log)) and args.action != "trace":
        parser.error("--scenario, --step, --log and --base-log apply to trace")
    if any(value is not None for value in (args.port, args.seconds, args.touch)) and args.action != "observe":
        parser.error("--port, --seconds and --touch apply to observe")
    if args.app and args.action not in ("observe", "trace"):
        parser.error("--app applies to observe and trace")
    if args.side and (args.action not in ("observe", "trace") or args.module != "daily-interaction"):
        parser.error("--side applies to daily-interaction observe or trace")
    if (args.display_report or args.observation) and args.action not in ("summarize", "compare"):
        parser.error("--display-report and --observation apply to summarize and compare")
    if (args.baseline_report or args.baseline_observation) and args.action != "compare":
        parser.error("--baseline-report and --baseline-observation apply to compare")
    if args.action in ("contract", "trace", "summarize", "compare") and args.module is None:
        parser.error(f"{args.action} requires a module")
    if args.module is None:
        if args.browser:
            parser.error("--browser requires a module and check")
        print(json.dumps({key: value["name"] for key, value in modules.items()}, ensure_ascii=False, indent=2))
        return 0

    module = modules[args.module]
    if args.browser and (args.action != "check" or not module.get("browser_check")):
        parser.error("--browser requires a module with a browser check")
    if args.action == "check":
        try:
            module_files(module)
        except ValueError as error:
            parser.error(str(error))
        return check_registered(module, browser=args.browser)
    if args.action == "trace":
        if not module.get("observation", {}).get("interaction_trace"):
            parser.error(f"{args.module} has no interaction trace")
        if args.log and (not args.scenario or not args.app):
            parser.error("trace replay requires --log, --scenario and --app")
        if not args.log and (args.app or args.side or args.base_log):
            parser.error("--app, --side and --base-log require a trace --log")
        sys.path.insert(0, str(ROOT))
        from scripts.interaction_trace import build_contract, replay_files, select_step

        try:
            if args.output:
                output = args.output.resolve()
                sources = {ROOT / "contracts/dev-modules.v1.json"}
                sources.update(path.resolve() for path in (args.log, args.base_log) if path is not None)
                if sources.intersection((output, output.with_suffix(".tmp").resolve())):
                    parser.error("trace output would overwrite an input")
            document = (replay_files(args.log, args.scenario, args.app, side=args.side, base_log=args.base_log)
                        if args.log else build_contract(args.scenario))
            document = select_step(document, args.step)
            if args.output:
                output.parent.mkdir(parents=True, exist_ok=True)
                write_json(output, document)
                print(output)
            else:
                print(json.dumps(document, ensure_ascii=False, indent=2))
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return 1 if document.get("result") in ("failed", "inconclusive") else 0
    if args.action == "contract":
        if not module.get("preview", {}).get("scene_contract"):
            parser.error(f"{args.module} has no scene contract")
        sys.path.insert(0, str(ROOT))
        from scripts.display_menu_contract import build_contract

        source = ROOT / module["sources"]["canonical_display_scene"]
        layout_path = args.layout or source
        try:
            contract = build_contract(layout_path, scene=args.scene, object_id=args.object)
            if args.output:
                output = args.output.resolve()
                protected = {source.resolve(), layout_path.resolve()}
                if output in protected or output.with_suffix(".tmp").resolve() in protected:
                    parser.error("contract output would overwrite an input layout")
                output.parent.mkdir(parents=True, exist_ok=True)
                write_json(output, contract)
                print(output)
            else:
                print(json.dumps(contract, ensure_ascii=False, indent=2))
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return 0
    if args.action == "preview":
        if "preview" not in module:
            parser.error(f"{args.module} has no preview")
        if offline_report := module["preview"].get("offline_report"):
            if args.firmware or args.layout:
                parser.error("offline report preview uses the recorded replay output")
            output = ROOT / offline_report
            if not output.is_file():
                parser.error(f"registered replay output is missing: {offline_report}")
            if args.output and args.output.resolve() != output.resolve():
                args.output.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(output, args.output)
                output = args.output
            print(output)
            return 0
        sys.path.insert(0, str(ROOT))
        from display_menu_preview import DEFAULT_OUTPUT, LAYOUT, build_preview

        try:
            if feature := module.get("preview_feature"):
                from scripts.dev_features import feature_index
                entry = feature_index(modules=modules)[feature]
                default = WORK / (args.module + "-preview") / "index.html"
                output = build_preview(args.output or default, args.layout or LAYOUT, start_page=entry["page"])
            elif args.firmware or args.layout:
                output = build_preview(args.output or DEFAULT_OUTPUT.with_name("firmware.html"), args.layout or LAYOUT)
            else:
                output = (args.output or DEFAULT_OUTPUT).resolve()
                output.parent.mkdir(parents=True, exist_ok=True)
                source = ROOT / module["preview"]["design_reference"]
                shutil.copyfile(source, output)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(output)
        return 0
    if args.action == "observe":
        if "observation" not in module or not args.port or (args.touch and not args.app):
            parser.error("observe needs a supported module and --port. A test touch also needs --app.")
        if voice_trial := module["observation"].get("voice_gaze_trial"):
            if not args.app or args.touch:
                parser.error("daily-interaction observe needs --app and reads the USB console passively")
            command = [sys.executable, str(ROOT / voice_trial), "capture",
                       "--port", args.port, "--app", args.app]
            if args.side:
                command.extend(("--side", args.side))
            if args.seconds is not None:
                command.extend(("--seconds", str(args.seconds)))
            return subprocess.run(command, cwd=ROOT).returncode
        sys.path.insert(0, str(ROOT))
        from display_menu_observation import run_observation

        try:
            report = run_observation(args.port, 16 if args.seconds is None else args.seconds,
                                     expected_app=args.app, touch=args.touch)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return 0 if report["result"] == "observed" else 1
    if args.action in ("summarize", "compare"):
        if not module.get("observation", {}).get("performance_summary") or not args.display_report:
            parser.error(f"{args.action} needs a supported module and --display-report")
        if args.action == "compare" and not args.baseline_report:
            parser.error("compare needs --baseline-report")
        sys.path.insert(0, str(ROOT))
        from scripts.display_menu_performance import write_performance_comparison, write_performance_summary

        try:
            if args.action == "compare":
                write_performance_comparison(args.baseline_report, args.display_report, args.output,
                                             baseline_observations=args.baseline_observation,
                                             candidate_observations=args.observation,
                                             budget=args.budget, require_budget=args.require_budget)
            else:
                write_performance_summary(args.display_report, args.observation, args.output)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return 0
    print(json.dumps(module, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
