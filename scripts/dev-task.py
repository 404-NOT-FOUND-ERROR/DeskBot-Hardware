#!/usr/bin/env python3
"""Plan and resume module checks and firmware builds by task ID."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import mkdtemp

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
from scripts.build_log import WORK, clean_log, diagnose, write_json
from scripts.dev_module_checks import load_modules, module_files, run_check, verify_browser_report
from scripts.build_recipes import digest, firmware_python, local_pairing, resolve_recipe, task_build_inputs, verify_build_report
from scripts.performance_retest import compact


RUN_ROOT = WORK / "task-runs"
SCHEMA = "deskbot.agent_task/v1"
RUN_ID = re.compile(r"task-[a-z0-9_]{8}")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def repository_path(path):
    return path.relative_to(ROOT).as_posix()


def plan(module_id, scenario_id=None, recipe_id=None, wifi_profile=None):
    module = load_modules().get(module_id)
    if module is None:
        raise ValueError(f"unknown module: {module_id}")
    paths = module_files(module)
    scenario = module.get("scenarios", {}).get(scenario_id) if scenario_id else None
    if scenario_id and scenario is None:
        raise ValueError(f"unknown scenario for {module_id}: {scenario_id}")

    # Preserve executable preview and observation inputs, not navigation history.
    paths.extend(("scripts/dev-task.py", "scripts/dev_module_checks.py",
                  "scripts/build_recipes.py", "scripts/build_log.py"))
    inputs = {}
    for path in sorted(set(paths)):
        with (ROOT / path).open("rb") as stream:
            inputs[path] = file_digest(stream, "sha256").hexdigest()
    check_contract = {
        key: module.get(key) for key in (
            "id", "build_profile", "sources", "interfaces", "check", "observation",
            "check_environment", "check_inputs", "check_python_imports", "browser_check",
        )
    }
    check_contract["preview"] = {key: value for key, value in module.get("preview", {}).items()
                                 if key != "design_reference"}
    check_contract["scenario"] = [scenario_id, scenario]
    fingerprint = sha256(json.dumps([check_contract, inputs], sort_keys=True).encode("utf-8")).hexdigest()
    stages = [{"id": "module-check", "state": "pending", "attempts": []}]
    if module.get("browser_check"):
        stages.append({"id": "browser-check", "state": "pending", "attempts": []})
    result = {
        "schema": SCHEMA,
        "scope": "host",
        "module_id": module_id,
        "module_name": module["name"],
        "build_profile": module["build_profile"],
        "scenario_id": scenario_id,
        "scenario": scenario,
        "sources": module["sources"],
        "interfaces": module["interfaces"],
        "references": module["history"],
        "preview": module.get("preview"),
        "checks": module["check"],
        "check_inputs": module.get("check_inputs", []),
        "browser_check": module.get("browser_check"),
        "input_digest": fingerprint,
        "stages": stages,
    }
    if recipe_id:
        recipe = resolve_recipe(recipe_id)
        if module["build_profile"] != recipe["profile"]:
            raise ValueError("module and build recipe use different hardware profiles")
        if recipe["pairing"] == "local" and wifi_profile is None:
            raise ValueError(f"--recipe {recipe_id} requires --wifi-profile")
        if recipe["pairing"] == "loopback" and wifi_profile is not None:
            raise ValueError("the loopback recipe generates its own pairing")
        pairing = local_pairing(Path(wifi_profile)) if wifi_profile is not None else None
        inputs = [fingerprint, recipe, pairing, task_build_inputs()]
        result.update(scope="firmware", recipe=recipe, wifi_profile=pairing,
                      input_digest=sha256(json.dumps(inputs, sort_keys=True).encode("utf-8")).hexdigest())
        stages.extend({"id": name, "state": "pending", "attempts": []}
                      for name in ("doctor", "build", "artifact-check"))
    elif wifi_profile is not None:
        raise ValueError("--wifi-profile requires --recipe")
    return result, module


def start(module_id, scenario_id, recipe_id=None, wifi_profile=None):
    manifest, _ = plan(module_id, scenario_id, recipe_id, wifi_profile)
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    path = Path(mkdtemp(prefix="task-", dir=RUN_ROOT)) / "manifest.json"
    manifest.update(run_id=path.parent.name, created_at=now())
    write_json(path, manifest)
    return path, manifest


def manifest_path(run_id):
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("expected a task run ID such as task-ab12cd34")
    return RUN_ROOT / run_id / "manifest.json"


def load_manifest(path):
    try:
        manifest = json.loads(path.read_bytes())
    except FileNotFoundError as error:
        raise ValueError(f"unknown task run: {path.parent.name}") from error
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA or manifest.get("run_id") != path.parent.name:
        raise ValueError(f"invalid task manifest: {path}")
    return manifest


@contextmanager
def claim_run(path, *, lock_path=None):
    if not path.is_file():
        raise ValueError(f"unknown task run: {path.parent.name}")
    with (lock_path or path.with_name("check.lock")).open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError(f"a check is already running for {(lock_path or path.parent).name}") from error
        yield  # Closing the file releases the lock on exit or interruption.


def next_stage(manifest):
    return next((stage for stage in manifest["stages"] if stage["state"] != "passed"), None)


def replan(manifest):
    if manifest.get("recipe"):
        pairing = manifest.get("wifi_profile")
        return plan(manifest["module_id"], manifest["scenario_id"], manifest["recipe"]["id"],
                    ROOT / pairing["path"] if pairing else None)
    return plan(manifest["module_id"], manifest["scenario_id"])


def view(path, manifest, *, inputs_current=True, input_error=None):
    pending = next_stage(manifest)
    run_id = manifest["run_id"]
    if not inputs_current:
        restart = ["python", "scripts/dev-task.py", "start", manifest["module_id"]]
        if manifest["scenario_id"]:
            restart.extend(("--scenario", manifest["scenario_id"]))
        if manifest.get("recipe"):
            restart.extend(("--recipe", manifest["recipe"]["id"]))
        if manifest.get("wifi_profile"):
            restart.extend(("--wifi-profile", '"' + manifest["wifi_profile"]["path"] + '"'))
        command = " ".join(restart)
    else:
        command = f"python scripts/dev-task.py check {run_id}" if pending else None
    stages = []
    for stage in manifest["stages"]:
        attempts = stage["attempts"]
        stages.append({
            "id": stage["id"], "state": stage["state"], "attempt_count": len(attempts),
            "last_attempt": attempts[-1] if attempts else None,
        })
    device = manifest.get("device")
    verification = (device or {}).get("verification")
    if device and not inputs_current:
        command = None
    action = None
    if device and not pending and inputs_current:
        from scripts import dev_task_verify
        if verification:
            action = verification["next"]
        elif (device.get("installation") and device.get("automatic_result") == "passed"
              and (manifest.get("recipe") or {}).get("features", {}).get("display_lab")):
            action = "verify"
        command = dev_task_verify.command(run_id, action)
        if action == "compare":
            first = next(iter(verification.get("retest", {}).get("actions", [])), {})
            if first.get("method") in (*dev_task_verify.FOCUS_ROUTES, "voice"):
                command = dev_task_verify.command(run_id, first["method"])
    acceptance = None
    if device or manifest.get("scope") == "device":
        evidence = device or {}
        manual = evidence.get("manual_acceptance")
        manual = manual if isinstance(manual, dict) else {}
        acceptance = "pending"
        if "failed" in manual.values():
            acceptance = "failed"
        elif (pending is None and inputs_current and evidence.get("automatic_result") == "passed"
              and evidence.get("observed_boot_id") and manual.get("screen") == "passed"
              and manual.get("three_round_voice") == "passed"):
            acceptance = "passed"
    recovery = (device or {}).get("recovery", {})
    retry_restore = recovery.get("result") in ("running", "failed")
    restored = recovery.get("result") == "passed"
    if retry_restore:
        action, command, acceptance = None, f"python scripts/dev-task.py recover {run_id}", "pending"
    elif restored:
        action, command, acceptance = None, None, "pending"
    return {
        "run_id": run_id,
        "module_id": manifest["module_id"],
        "scenario_id": manifest["scenario_id"],
        "scope": manifest["scope"],
        "result": "recovery-pending" if retry_restore else "restored" if restored else "stale" if not inputs_current else pending["state"] if pending else "passed",
        "input_error": input_error,
        "next_stage": pending["id"] if pending and not (restored or retry_restore) else None,
        "next_command": command,
        "manifest": repository_path(path),
        "module_name": manifest["module_name"],
        "build_profile": manifest["build_profile"],
        "recipe": manifest.get("recipe"),
        "scenario": manifest["scenario"],
        "device": device if not verification else {
            **device, "verification": dict(compact(verification), identity=verification["identity"])
        },
        "acceptance": acceptance,
        "verification_next": action,
        "recovery_command": f"python scripts/dev-task.py recover {run_id}" if device and device.get("live_run") and recovery.get("result") != "passed" else None,
        "stages": stages,
    }


def show(path):
    manifest = load_manifest(path)
    if manifest.get("device"):
        try:
            task_build(manifest)
            if manifest["device"].get("verification"):
                from scripts.dev_task_verify import check_install, check_saved
                check_install(manifest["device"])
                check_saved(manifest["device"])
        except (OSError, ValueError, KeyError) as error:
            return view(path, manifest, inputs_current=False, input_error=str(error))
        return view(path, manifest)
    try:
        current, _ = replan(manifest)
    except (OSError, ValueError, KeyError) as error:
        return view(path, manifest, inputs_current=False, input_error=str(error))
    same_inputs = current["input_digest"] == manifest["input_digest"]
    return view(path, manifest, inputs_current=same_inputs,
                input_error=None if same_inputs else "Registered inputs changed since the run started.")


def run_firmware_stage(path, manifest, stage, attempt, log):
    runs = WORK / "build-runs"
    runs.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix=stage["id"] + "-", dir=runs))
    receipt = folder / "report.json"
    attempt.update(build_run=folder.name, build_report=repository_path(receipt))
    write_json(path, manifest)
    try:
        interpreter = firmware_python()
    except subprocess.CalledProcessError as error:
        raise ValueError((error.stderr or "").strip() or "ESP-IDF Python lookup failed") from error
    command = [interpreter, "-B", str(ROOT / "scripts/idf-build.py"), stage["id"],
               "--recipe", manifest["recipe"]["id"], "--run-id", folder.name,
               "--task-run-id", manifest["run_id"]]
    if stage["id"] == "build" and manifest.get("wifi_profile"):
        command.extend(("--wifi-profile", str(ROOT / manifest["wifi_profile"]["path"])))
    with log.open("wb") as stream:
        code = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT).returncode
    if receipt.is_file():
        result = json.loads(receipt.read_bytes())
        if (result.get("exit_code") != code or result.get("run") != folder.name
                or result.get("action") != stage["id"] or result.get("task_run_id") != manifest["run_id"]
                or result.get("recipe") != manifest["recipe"]):
            raise ValueError("builder did not produce the matching task report")
        attempt["build_report_sha256"] = digest(receipt)
        attempt["diagnostic"] = result.get("diagnostic")
    elif code == 0:
        raise ValueError("builder did not produce a task report")
    return code


def check_task_artifacts(manifest, log, report_path):
    build_stage = next(entry for entry in manifest["stages"] if entry["id"] == "build")
    built = build_stage["attempts"][-1]
    build_id = built["build_run"]
    if not re.fullmatch(r"build-[a-z0-9_]{8}", build_id):
        raise ValueError("expected the task's build run ID")
    receipt = WORK / "build-runs" / build_id / "report.json"
    if (repository_path(receipt) != built["build_report"]
            or digest(receipt) != built["build_report_sha256"]):
        raise ValueError("the completed build report changed before artifact verification")
    result = verify_build_report(receipt, recipe=manifest["recipe"], task_run_id=manifest["run_id"])
    write_json(report_path, result)
    log.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


def task_build(manifest):
    stage = next((item for item in manifest["stages"] if item["id"] == "build"), None)
    checked = next((item for item in manifest["stages"] if item["id"] == "artifact-check"), None)
    if not stage or stage["state"] != "passed" or not checked or checked["state"] != "passed":
        raise ValueError("complete build and artifact verification before attaching a device")
    attempt = stage["attempts"][-1]
    if not re.fullmatch(r"build-[a-z0-9_]{8}", attempt["build_run"]):
        raise ValueError("invalid task build run ID")
    receipt = WORK / "build-runs" / attempt["build_run"] / "report.json"
    if (repository_path(receipt) != attempt["build_report"]
            or digest(receipt) != attempt["build_report_sha256"]):
        raise ValueError("the task build report changed")
    verified = verify_build_report(receipt, task_run_id=manifest["run_id"])
    report = json.loads(receipt.read_bytes())
    if report.get("recipe") != manifest.get("recipe"):
        raise ValueError("the task and archived build use different recipes")
    device = manifest.get("device")
    if device and (device["build_report"] != repository_path(receipt)
                   or device["build_report_sha256"] != digest(receipt)
                   or device["candidate_app_elf_sha256"] != report["app_elf_sha256"]):
        raise ValueError("device target differs from the task's archived candidate")
    return receipt, report, verified


def attach_device(path, *, baseline_run, rollback_edition, port, workbench=None):
    from scripts import dev_task_device

    with claim_run(path):
        manifest = load_manifest(path)
        build_path, build, _ = task_build(manifest)
        dev_task_device.attach(manifest, build_path, build, baseline_run=baseline_run,
                               rollback_edition=rollback_edition, port=port, workbench=workbench)
        write_json(path, manifest)
        return view(path, manifest)


def verify_device(path, *, live=False, listen=None, rerun_tools=False, focus=None, **reports):
    """Only post-install actions are reachable from this entry point."""
    from scripts import dev_task_device as device, dev_task_verify as verify

    if focus and (not live or listen is not None or rerun_tools or any(reports.values())
                  or focus not in verify.FOCUS_ROUTES):
        raise ValueError("--focus requires --live and a single action without other samples")
    if rerun_tools and (not live or reports.get("display_report")):
        raise ValueError("--rerun-tools requires --live without an imported tools report")
    if listen is not None and (not live or not 12 <= listen <= 600):
        raise ValueError("--listen requires --live and 12–600 seconds")
    with claim_run(path):
        manifest = load_manifest(path)
        d = manifest.get("device")
        if not d or not d.get("installation") or d.get("recovery"):
            raise ValueError("complete the task installation before verification")
        _, build, _ = task_build(manifest)
        if not build.get("display_lab"):
            raise ValueError("tools verification needs the diagnostic recipe, use check for standby observation")
        pending = next_stage(manifest)
        if pending and (not live or pending["id"] not in ("device-reconnect", "device-regression")):
            raise ValueError("complete the device checks or resume post-install checks with --live")
        if not live:
            return verify.evaluate(path, manifest, **reports)
        if focus and (pending or not d.get("verification", {}).get("comparison")):
            raise ValueError("complete the current boot comparison before a focused check")

        def publish():
            write_json(path, manifest)

        @contextmanager
        def access():
            with claim_run(path, lock_path=WORK / "device-COM4.lock"), device.port_access(manifest, publish):
                yield

        if not pending or pending["id"] == "device-regression":
            folder = Path(mkdtemp(prefix="verify-identity-", dir=path.parent))
            with access():
                verify.verify_fresh_identity(manifest, folder)
                publish()
        if focus and next_stage(manifest):
            raise ValueError("the device restarted, resume the new boot with --live before a focused check")
        while stage := next_stage(manifest):
            if stage["id"] not in ("device-reconnect", "device-regression"):
                raise ValueError("verification only resumes reconnect and regression")
            result, code = _check_stage(path, manifest)
            if code:
                raise ValueError(f"resume failed at {stage['id']}, inspect {result['manifest']}")
        checkpoint = verify.evaluate(path, manifest, **reports)
        if focus:
            request = verify.focus_request(checkpoint, focus)
            with access():
                focused = verify.run_tools(d, focus=request)
            return verify.evaluate(path, manifest, focus_report=(focus, focused))
        if rerun_tools and checkpoint["tools"]:
            checkpoint = verify.evaluate(path, manifest, restarting_tools=True)
        if not checkpoint["tools"]:
            with access():
                tools = verify.run_tools(d)
            checkpoint = verify.evaluate(path, manifest, display_report=tools)
        if listen:
            folder = Path(mkdtemp(prefix="verify-voice-", dir=path.parent))
            with access():
                print(f"Listening for {listen} seconds · {repository_path(folder)}", file=sys.stderr, flush=True)
                report = verify.listen(d, folder, listen)
            checkpoint = verify.evaluate(path, manifest, observations=[report])
        return checkpoint


def record_acceptance(path, *, screen_status, voice_status, boot_id):
    with claim_run(path):
        manifest = load_manifest(path)
        task_build(manifest)
        device = manifest.get("device")
        if (not device or device.get("recovery") or not boot_id or next_stage(manifest) is not None
                or device.get("observed_boot_id") != boot_id or device.get("automatic_result") != "passed"):
            raise ValueError("acceptance requires the task's completed device checks and observed boot ID")
        if device.get("verification"):
            from scripts.dev_task_verify import check_install, check_saved
            check_install(device)
            check_saved(device)
        device["manual_acceptance"] = {"screen": screen_status, "three_round_voice": voice_status}
        device["accepted_at"] = now()
        write_json(path, manifest)
        return view(path, manifest)


def recover_device(path):
    from scripts import dev_task_device

    with claim_run(path):
        manifest = load_manifest(path)
        if not manifest.get("device", {}).get("live_run"):
            raise ValueError("the task has no device transaction to recover")
        run = Path(mkdtemp(prefix="device-recovery-", dir=path.parent))
        with claim_run(path, lock_path=WORK / "device-COM4.lock"):
            record = dict(result="running", run=manifest["device"]["live_run"],
                          log=repository_path(run / "checks.log"), attempted_at=now(), write_scope="app-only")
            manifest["device"]["recovery"] = record
            write_json(path, manifest)
            try:
                with dev_task_device.port_access(manifest, lambda: write_json(path, manifest)):
                    result = dev_task_device.restore(manifest, run / "checks.log")
            except Exception as error:
                record.update(result="failed", error=str(error))
                manifest["device"]["recovery"] = record
                write_json(path, manifest)
                write_json(run / "report.json", record)
                raise
        for stage in manifest["stages"]:
            if stage["id"].startswith("device-") and stage["id"] != "device-plan":
                stage["state"] = "pending"
        from scripts.dev_task_verify import archive
        archive(manifest["device"])
        manifest["device"].pop("automatic_result", None)
        write_json(run / "report.json", result)
        manifest["device"]["recovery"] = {
            **result, "report": repository_path(run / "report.json"),
            "report_sha256": digest(run / "report.json"), "attempted_at": record["attempted_at"],
        }
        write_json(path, manifest)
        return view(path, manifest)


def check(path, *, batch=False):
    with claim_run(path):
        manifest = load_manifest(path)
        if batch and ("device" in manifest or manifest.get("scope") not in {"host", "firmware"}):
            raise ValueError("--batch accepts only unattached host or firmware tasks")
        while True:
            result, code = _check_stage(path, manifest)
            if not batch or code or result["result"] == "passed":
                return result, code


def _check_stage(path, manifest):
    if manifest.get("device"):
        if manifest["device"].get("recovery", {}).get("result") in ("running", "failed"):
            raise ValueError("resume the interrupted recovery with dev-task.py recover " + manifest["run_id"])
        _, build, _ = task_build(manifest)
        module = None
    else:
        current, module = replan(manifest)
        if [s["id"] for s in manifest["stages"]] != [s["id"] for s in current["stages"]]:
            raise ValueError("unexpected verification stages for this task")
        if current["input_digest"] != manifest["input_digest"]:
            raise ValueError("registered inputs changed; use show for the command to start a new run")

    stage = next_stage(manifest)
    if not stage:
        return view(path, manifest), 0

    attempts = stage["attempts"]
    if stage["state"] == "running":
        attempts[-1].update(state="interrupted", finished_at=now())

    folder = Path(mkdtemp(prefix=stage["id"] + "-", dir=path.parent))
    log = folder / "checks.log"
    report = None
    if stage["id"] == "browser-check":
        report = folder / "browser-results.json"
    elif stage["id"] == "artifact-check":
        report = folder / "artifacts.json"
    elif stage["id"].startswith("device-"):
        report = folder / "report.json"
    attempt = {"state": "running", "started_at": now(), "log": repository_path(log)}
    attempts.append(attempt)
    stage["state"] = "running"
    write_json(path, manifest)

    input_error = None
    try:
        if stage["id"].startswith("device-"):
            from scripts import dev_task_device

            attempt["tool_sha256"] = digest(Path(dev_task_device.__file__))
            with claim_run(path, lock_path=WORK / "device-COM4.lock"):
                publish = lambda: write_json(path, manifest)
                if stage["id"] == "device-plan":
                    result = dev_task_device.step(manifest, build, stage["id"], folder, log, publish)
                else:
                    with dev_task_device.port_access(manifest, publish):
                        result = dev_task_device.step(manifest, build, stage["id"], folder, log, publish)
            write_json(report, result)
            with log.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(result, ensure_ascii=False) + "\n")
            code = 0
        elif stage["id"] in {"doctor", "build"}:
            code = run_firmware_stage(path, manifest, stage, attempt, log)
        elif stage["id"] == "artifact-check":
            code = check_task_artifacts(manifest, log, report)
        else:
            code = run_check(module, log, browser_report=report)
        if code == 0 and stage["id"] == "browser-check":
            verify_browser_report(report)
        if manifest.get("device"):
            task_build(manifest)
        else:
            after, _ = replan(manifest)
            if after["input_digest"] != manifest["input_digest"]:
                input_error = "Registered inputs changed during the check."
                raise ValueError(input_error)
    except (OSError, ValueError, KeyError) as error:
        with log.open("ab") as stream:
            stream.write(f"\nVerification error: {error}\n".encode("utf-8"))
        code = 1

    state = "passed" if code == 0 else "failed"
    stage["state"] = state
    attempt.update(state=state, exit_code=code, finished_at=now(),
                   diagnostic=(attempt.get("diagnostic") or diagnose(clean_log(log).splitlines())) if code else None)
    if report is not None and report.is_file():
        attempt["report"] = repository_path(report)
    write_json(path, manifest)
    return view(path, manifest, inputs_current=input_error is None, input_error=input_error), code


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for action, help_text in (
        ("plan", "print a read-only plan using the module registry"),
        ("start", "save the plan and allocate a task ID"),
    ):
        entry = commands.add_parser(action, help=help_text)
        entry.add_argument("module")
        entry.add_argument("--scenario", help="scenario ID registered for the module")
        entry.add_argument("--recipe", help="append doctor, build and archived-artifact verification")
        entry.add_argument("--wifi-profile", type=Path, help="local paired profile for daily/diagnostic recipes")
    for action, help_text in (
        ("show", "read the last result and the next command"),
        ("check", "run the first incomplete verification stage"),
        ("recover", "restore this task's saved device transaction"),
    ):
        entry = commands.add_parser(action, help=help_text)
        entry.add_argument("run_id")
        if action == "check":
            entry.add_argument("--batch", action="store_true",
                               help="run remaining computer stages until failure or completion, excluding device tasks")
    attach_command = commands.add_parser("attach-device", help="continue an archived build on a registered device")
    attach_command.add_argument("run_id")
    attach_command.add_argument("--baseline-run", type=Path, required=True)
    attach_command.add_argument("--rollback-edition", required=True)
    attach_command.add_argument("--port", default="COM4")
    attach_command.add_argument("--workbench", help="local workbench URL that currently owns the head USB port")
    verify = commands.add_parser("verify", help="resume post-install diagnostics from local reports")
    verify.add_argument("run_id")
    verify.add_argument("--display-report", type=Path, help="existing tools report from this installation")
    verify.add_argument("--observation", type=Path, action="append", default=[], help="same-boot passive observation")
    verify.add_argument("--baseline-report", type=Path, help="baseline tools report for comparison")
    verify.add_argument("--baseline-observation", type=Path, action="append", default=[])
    verify.add_argument("--live", action="store_true", help="check USB identity and run missing diagnostics")
    verify.add_argument("--rerun-tools", action="store_true", help="repeat the 16 diagnostic steps during --live")
    from scripts.display_menu_observation import FOCUS_ROUTES
    verify.add_argument("--focus", choices=tuple(FOCUS_ROUTES), help="replay a home-to-home segment at the baseline state")
    verify.add_argument("--listen", type=int, metavar="SECONDS", help="add a passive observation during --live")
    acceptance_command = commands.add_parser("accept", help="record the user's same-version screen and three-round voice result")
    acceptance_command.add_argument("run_id")
    acceptance_command.add_argument("--boot-id", required=True)
    acceptance_command.add_argument("--screen-status", choices=("pending", "passed", "failed"), required=True)
    acceptance_command.add_argument("--voice-status", choices=("pending", "passed", "failed"), required=True)
    args = parser.parse_args()

    try:
        code = 0
        if args.action == "plan":
            output, _ = plan(args.module, args.scenario, args.recipe, args.wifi_profile)
        elif args.action == "start":
            path, manifest = start(args.module, args.scenario, args.recipe, args.wifi_profile)
            output = view(path, manifest)
        elif args.action == "show":
            output = show(manifest_path(args.run_id))
        elif args.action == "attach-device":
            output = attach_device(manifest_path(args.run_id), baseline_run=args.baseline_run,
                                   rollback_edition=args.rollback_edition, port=args.port, workbench=args.workbench)
        elif args.action == "verify":
            if args.live and sys.platform == "win32":
                try:
                    import serial
                except ModuleNotFoundError:
                    interpreter = firmware_python()
                    if Path(interpreter).resolve() == Path(sys.executable).resolve():
                        raise ValueError("live observation requires pyserial in the ESP-IDF environment")
                    return subprocess.run([interpreter, "-B", str(Path(__file__).resolve()), *sys.argv[1:]]).returncode
            checkpoint = verify_device(manifest_path(args.run_id), live=args.live, listen=args.listen,
                                       rerun_tools=args.rerun_tools, focus=args.focus, display_report=args.display_report,
                                       observations=args.observation,
                                       baseline_report=args.baseline_report,
                                       baseline_observations=args.baseline_observation)
            output = compact(checkpoint)
            current = load_manifest(manifest_path(args.run_id))
            progress = view(manifest_path(args.run_id), current)
            output.update(run_id=args.run_id, boot_id=checkpoint["identity"]["boot_id"],
                          acceptance=progress["acceptance"], next_command=progress["next_command"])
            if (checkpoint.get("budget") or {}).get("status") == "failed":
                code = 1
        elif args.action == "recover":
            output = recover_device(manifest_path(args.run_id))
        elif args.action == "accept":
            output = record_acceptance(manifest_path(args.run_id), screen_status=args.screen_status,
                                       voice_status=args.voice_status, boot_id=args.boot_id)
        else:
            output, code = check(manifest_path(args.run_id), batch=args.batch)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"dev-task: {error}\n")
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
