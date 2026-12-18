#!/usr/bin/env python3
"""Discover, preview and verify a DeskBot firmware module."""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build_log import ROOT, clean_log, diagnose, new_run, print_excerpt, write_json


def test_target(entry: str) -> str:
    path, _, case = entry.partition("::")
    module = path.removesuffix(".py").replace("/", ".")
    return f"{module}.{case}" if case else module


def check(module: dict, browser: bool) -> int:
    run = new_run("module-checks", module["id"])
    log = run / "tests.log"
    env = dict(os.environ, PYTHONUTF8="1")
    env.update(module.get("check_environment", {}))
    test_modules = [test_target(entry) for entry in module["check"]]
    with log.open("wb") as stream:
        process = subprocess.run(
            [sys.executable, "-m", "unittest", "-v", *test_modules],
            cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
        )
        if process.returncode == 0 and browser:
            browser_module = module["browser_check"].removesuffix(".py").replace("/", ".")
            browser_report = run / "browser-results.json"
            process = subprocess.run(
                [sys.executable, "-m", browser_module, str(browser_report)],
                cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
            )
    diagnostic = diagnose(clean_log(log).splitlines()) if process.returncode else None
    report = {
        "schema": "deskbot.dev_module_check/v1", "module": module["id"],
        "exit_code": process.returncode, "tests": module["check"],
        "log": str(log), "diagnostic": diagnostic,
    }
    if browser and (run / "browser-results.json").is_file():
        report["browser_report"] = str(run / "browser-results.json")
    write_json(run / "report.json", report)
    print(f"{module['id']} {'failed' if process.returncode else 'passed'} · {log}")
    print_excerpt(diagnostic)
    return process.returncode


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    registry = json.loads((ROOT / "contracts/dev-modules.v1.json").read_bytes())
    modules = {record["id"]: record for record in registry["modules"]}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", nargs="?", choices=modules)
    parser.add_argument("action", nargs="?", default="show",
                        choices=("show", "check", "preview", "observe", "summarize"))
    parser.add_argument("--layout", type=Path, help="use an alternate layout in the preview")
    parser.add_argument("--output", type=Path, help="write the preview HTML or performance summary JSON to this file")
    parser.add_argument("--firmware", action="store_true", help="preview the implemented UI from the firmware layout")
    parser.add_argument("--browser", action="store_true", help="include the module's browser regression")
    parser.add_argument("--port", help="body USB port for observe")
    parser.add_argument("--seconds", type=int, help="observe duration from 12 to 600 seconds")
    parser.add_argument("--app", help="expected App ELF SHA-256, required for a test touch")
    parser.add_argument("--display-report", type=Path, help="completed display regression for summarize")
    parser.add_argument("--observation", type=Path, action="append", default=[],
                        help="include an additional observation from the same boot in summarize")
    parser.add_argument("--touch", choices=("home-tap", "menu-open", "muyu-tap", "menu-back",
                                            "memo-open", "memo-back"),
                        help="send one touch on the diagnostic App")
    args = parser.parse_args()
    if (args.layout or args.firmware) and args.action != "preview":
        parser.error("--layout and --firmware apply to preview")
    if args.output and args.action not in ("preview", "summarize"):
        parser.error("--output applies to preview and summarize")
    if any(value is not None for value in (args.port, args.seconds, args.app, args.touch)) and args.action != "observe":
        parser.error("--port, --seconds, --app and --touch apply to observe")
    if (args.display_report or args.observation) and args.action != "summarize":
        parser.error("--display-report and --observation apply to summarize")
    if args.action == "summarize" and args.module is None:
        parser.error("summarize requires a module")
    if args.module is None:
        if args.browser:
            parser.error("--browser requires a module and check")
        print(json.dumps({key: value["name"] for key, value in modules.items()}, ensure_ascii=False, indent=2))
        return 0

    module = modules[args.module]
    if args.browser and (args.action != "check" or not module.get("browser_check")):
        parser.error("--browser requires a module with a browser check")
    paths = [*module["sources"].values(), *module["interfaces"].values(),
             *(entry.partition("::")[0] for entry in module["check"]),
             *module["history"].values(), *module.get("preview", {}).values(),
             *module.get("observation", {}).values()]
    if module.get("browser_check"):
        paths.append(module["browser_check"])
    for path in paths:
        if not (ROOT / path).is_file():
            parser.error(f"registered file is missing: {path}")
    if args.action == "check":
        return check(module, args.browser)
    if args.action == "preview":
        if "preview" not in module:
            parser.error(f"{args.module} has no preview")
        sys.path.insert(0, str(ROOT))
        from display_menu_preview import DEFAULT_OUTPUT, LAYOUT, MEMO_OUTPUT, build_preview

        try:
            memo = args.module == "device-memo"
            if memo or args.firmware or args.layout:
                default = MEMO_OUTPUT if memo else DEFAULT_OUTPUT.with_name("firmware.html")
                output = build_preview(args.output or default, args.layout or LAYOUT,
                                       start_page="MEMO" if memo else "DUMMY")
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
        sys.path.insert(0, str(ROOT))
        from display_menu_observation import run_observation

        try:
            report = run_observation(args.port, 16 if args.seconds is None else args.seconds,
                                     expected_app=args.app, touch=args.touch)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return 0 if report["result"] == "observed" else 1
    if args.action == "summarize":
        if not module.get("observation", {}).get("performance_summary") or not args.display_report:
            parser.error("summarize needs a supported module and --display-report")
        sys.path.insert(0, str(ROOT))
        from scripts.display_menu_performance import write_performance_summary

        try:
            write_performance_summary(args.display_report, args.observation, args.output)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return 0
    print(json.dumps(module, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
