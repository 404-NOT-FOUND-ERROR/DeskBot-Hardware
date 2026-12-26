"""Continue a verified firmware task through the existing device transaction."""

from contextlib import contextmanager
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import re
from uuid import uuid4

from scripts.build_log import ROOT
from scripts.build_recipes import digest
from protocol import studio_app_deployment as tx
from protocol.device_link import validate_hello
from protocol.wifi_trial_deployment import ReviewedTrial, app_elf, installed_pair


STAGES = ("device-plan", "device-preflight", "device-install", "device-reconnect", "device-regression")
DEPLOYER = ROOT / "scripts/deploy-wifi-trial.py"


def relative(path):
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def folder(path):
    path = path.resolve(strict=True)
    if not path.is_relative_to((ROOT / "tmp").resolve()) or not path.is_dir():
        raise ValueError("device records must be under the repository tmp directory")
    return path


def attach(manifest, build_path, build, *, baseline_run, rollback_edition, port, workbench=None):
    if manifest.get("device"):
        raise ValueError("this task already has a device target")
    if port != "COM4":
        raise ValueError("the current App installer addresses the registered COM4 head")
    if not build.get("recipe") or build["recipe"]["pairing"] != "local":
        raise ValueError("device installation requires a daily or diagnostic device pairing")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", rollback_edition):
        raise ValueError("expected the retained baseline version label")
    baseline = folder(baseline_run)
    snapshot, original, identity, graph = installed_pair(baseline)
    assets = build["release_target"]["assets"]
    image = snapshot[assets["offset"]:assets["offset"] + assets["bytes"]]
    if (graph != build["resources"]["graph_sha256"]
            or tx.sha(image) != build["resources"]["image_sha256"]):
        raise ValueError("the installed resources differ from this App build. 角色图或资源镜像不匹配，"
                         "请在表情工作台核对配套 App 和 DFM1 镜像，使用联合安装或恢复原配套版本。")
    candidate_profile = build_path.parent / "wifi/expression"
    expression = json.loads((candidate_profile / "receiver.json").read_bytes())
    touch = json.loads((candidate_profile.parent / "touch/receiver.json").read_bytes())
    device_id = expression["device_id"]
    if (not re.fullmatch(r"device-[a-f0-9]{32}", device_id)
            or any(row.get("device_id") != device_id or row.get("lab") is not False
                   or row.get("firmware_sha256") != build["app_elf_sha256"] for row in (expression, touch))
            or expression["graph_sha256"] != graph):
        raise ValueError("candidate pairing differs from the archived build")
    if (baseline / "wifi-pins.json").is_file():
        hello = validate_hello(json.loads((baseline / "install-result.json").read_bytes())["boot"]["hello"])
        if hello["device_id"] != device_id or hello["firmware"]["app_elf_sha256"] != app_elf(original):
            raise ValueError("baseline HELLO differs from the device pairing or saved image")
    if workbench:
        from protocol.studio_shared_owner import SharedWorkbenchBridge
        SharedWorkbenchBridge(workbench, device_id)
    manifest["device"] = {
        "port": port,
        "baseline_run": relative(baseline),
        "rollback_edition": rollback_edition,
        "device_id": device_id,
        "identity_sha256": identity,
        "baseline_app_elf_sha256": app_elf(original),
        "candidate_app_elf_sha256": build["app_elf_sha256"],
        "build_report": relative(build_path),
        "build_report_sha256": digest(build_path),
        "profile": relative(candidate_profile),
        "graph_sha256": graph,
        "workbench": workbench,
        "manual_acceptance": {"screen": "pending", "three_round_voice": "pending"},
    }
    manifest["stages"].extend({"id": name, "state": "pending", "attempts": []} for name in STAGES)
    manifest["scope"] = "device"


@contextmanager
def port_access(manifest, publish):
    device = manifest["device"]
    if not device.get("workbench"):
        yield
        return
    from protocol.studio_shared_owner import SharedWorkbenchBridge

    owner = SharedWorkbenchBridge(device["workbench"], device["device_id"])
    lease = device.setdefault("usb_lease", {"request_id": "lease-" + uuid4().hex})
    publish()
    request = {"task_run_id": manifest["run_id"], "request_id": lease["request_id"]}
    owner.request("/api/body/maintenance", {
        **request, "action": "acquire", "port": device["port"], "device_id": device["device_id"],
    })
    lease["state"] = "acquired"
    publish()
    try:
        yield
    finally:
        state = None
        if device.get("live_run"):
            current = ROOT / device["live_run"]
            if (current / "deployment-state.json").is_file():
                state = tx.Journal(current, tx.load_recovery(current)).load()["phase"]
        if state not in {"restore_required", "candidate_verified", "restoring", "needs_recovery"}:
            try:
                lease.update(owner.request("/api/body/maintenance", {**request, "action": "release"}))
                lease["state"] = "released"
            except (OSError, ValueError) as error:
                lease.update(state="release_pending", error=str(error))
        publish()


def invoke(arguments, log):
    from contextlib import redirect_stdout

    with log.open("a", encoding="utf-8") as stream, redirect_stdout(stream):
        code = deployment_module().main(arguments)
    if code:
        raise ValueError(f"device transaction exited {code}, see the attempt log")


def allocate(manifest, purpose):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    name = manifest["run_id"].removeprefix("task-").replace("_", "-")
    path = ROOT / "tmp" / f"e3c-live-{stamp}-wifi-{name}-{purpose}"
    if not path.exists():
        return path
    # Each retry keeps the prior transaction and its rollback files.
    return path.with_name(path.name + "-" + uuid4().hex[:6])


def installed_record(device):
    run = folder(ROOT / device["live_run"])
    pins = json.loads((run / "wifi-pins.json").read_bytes())
    reviewed = ReviewedTrial(ROOT, pins)
    receipt = json.loads((run / "install-result.json").read_bytes())
    plan = reviewed.check_plan(tx.load(run))
    state = tx.Journal(run, plan).load()
    hello = validate_hello(receipt["boot"]["hello"])
    readback = receipt["readback"]
    if (plan.metadata["identity_sha256"] != device["identity_sha256"]
            or receipt.get("result") != "candidate_installed" or not state or state["phase"] != "installed"
            or hello["device_id"] != device["device_id"]
            or pins["build_report_sha256"] != device["candidate_build_report_sha256"]
            or pins["app_elf_sha256"] != device["candidate_app_elf_sha256"]
            or hello["firmware"]["app_elf_sha256"] != device["candidate_app_elf_sha256"]
            or state["boot"] != receipt["boot"] or state["readback"] != receipt["readback"]
            or not tx.matches_readback(plan, readback)
            or receipt["boot"].get("firmware_matches_candidate") is not True
            or receipt["boot"].get("normal_boot") is not True
            or receipt["boot"].get("hardware_matches_target") is not True
            or receipt["boot"].get("periodic_identity_verified") is not True):
        raise ValueError("installation evidence differs from the task's device or candidate")
    return run, plan, receipt


def installed_result(device, publish):
    run, plan, receipt = installed_record(device)
    device["installation"] = {"plan_id": plan.id, "boot_id": receipt["boot"]["hello"]["boot_id"],
                              "readback": receipt["readback"]}
    publish()
    return {"result": "passed", "run": relative(run), "plan_id": plan.id,
            "hello": receipt["boot"]["hello"], "readback": receipt["readback"]}


def capture_identity(port, seconds, run, *, expected_device, expected_app):
    from time import monotonic
    from scripts.display_menu_observation import console
    from protocol.studio_identity_observation import IdentityObservation
    import serial
    from serial.tools import list_ports

    selected = next((row for row in console.ports(list_ports) if row["port"] == port), None)
    if selected is None:
        raise ValueError(f"waiting for the registered head on {port}")
    observation = IdentityObservation()
    observation.link("connected", port, "task_device_identity")
    with (run / "identity.log").open("wb") as stream, console.open_console(serial, port) as connection:
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            if selected not in console.ports(list_ports):
                raise ValueError("USB identity changed during the device check")
            raw = connection.read(4096)
            stream.write(raw)
            observation.feed(raw)
            current = observation.snapshot()
            identity = current["identity"]
            if identity["status"] == "confirmed":
                hello = validate_hello(identity["hello"])
                if (hello["device_id"] != expected_device
                        or hello["firmware"]["app_elf_sha256"] != expected_app
                        or hello["hardware"]["flash_bytes"] != tx.FLASH
                        or hello["hardware"]["psram_bytes"] != 16 * 1024 * 1024):
                    raise ValueError("connected device or App differs from the task")
                return {"result": "passed", "port": port, "usb_key": selected["key"], "hello": hello}
    raise ValueError("fresh device HELLO was not received")


def deployment_module():
    spec = importlib.util.spec_from_file_location("task_device_deployment", DEPLOYER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def restore(manifest, log):
    device = manifest["device"]
    run = folder(ROOT / device["live_run"])
    pins = run / "wifi-pins.json"
    if not pins.is_file():
        source = ROOT / device["plan_run"] / "wifi-pins.json"
        tx.write_new(pins, source.read_bytes())
    plan = tx.load_recovery(run)
    journal = tx.Journal(run, plan)
    state = journal.load()
    saved = json.loads(pins.read_bytes())
    original = plan.rollback[:plan.metadata["original_bytes"]]
    if (plan.metadata["identity_sha256"] != device["identity_sha256"]
            or saved["app_elf_sha256"] != device["candidate_app_elf_sha256"]
            or saved["build_report_sha256"] != device["candidate_build_report_sha256"]
            or saved["original_sha256"] != tx.sha(original)
            or saved["rollback_edition"] != device.get("rollback_edition", saved["rollback_edition"])):
        raise ValueError("recovery point differs from the saved installation task")
    # A host crash after a verified restore may have left the manifest unwritten.
    if not state or state["phase"] != "restored":
        invoke(["recover", "--run", run.name], log)
        state = journal.load()
    recovery = restored_record(device, plan, state)
    device["recovery"] = recovery
    return recovery


def restored_record(device, plan, state):
    """Read the same receipt during recovery and later offline publication."""
    if not state or state["phase"] != "restored":
        raise ValueError("device recovery is pending")
    original = plan.rollback[:plan.metadata["original_bytes"]]
    readback = state.get("readback", {})
    boot = state.get("boot", {})
    hello = validate_hello(boot.get("hello", {}))
    if (state["plan_id"] != plan.id or plan.metadata["identity_sha256"] != device["identity_sha256"]
            or hello["firmware"]["app_elf_sha256"] != app_elf(original)
            or (device.get("installation") and (state["plan_id"] != device["installation"]["plan_id"]
                  or hello["device_id"] != device["device_id"]
                  or hello["boot_id"] in (device["installation"]["boot_id"], device.get("observed_boot_id"))))
            or not boot.get("periodic_identity_verified") or not boot.get("normal_boot")
            or not boot.get("hardware_matches_target")
            or any(readback.get(k) is not True for k in
                   ("app_byte_equal", "static_outside_app_equal", "runtime_nvs_preserved"))
            or readback.get("app_sha256") != plan.metadata["rollback_sha256"]
            or readback.get("app_bytes") != len(plan.rollback)):
        raise ValueError("restored App readback or original firmware boot did not match")
    return {
        "result": "passed", "run": device["live_run"],
        "plan_id": state["plan_id"], "boot_id": hello["boot_id"],
        "app_elf_sha256": hello["firmware"]["app_elf_sha256"],
        "app_sha256": tx.sha(original), "backup_sha256": readback["app_sha256"],
        "app_byte_equal": readback.get("app_byte_equal") is True,
        "static_outside_app_equal": readback.get("static_outside_app_equal") is True,
        "write_scope": "app-only", "runtime_nvs_preserved": readback.get("runtime_nvs_preserved"),
        "follow_up": ["核对原角色、菜单和闹钟备忘录", "按新开机编号复测三轮小智问答和底座转向"],
    }


def install(manifest, log, publish):
    device = manifest["device"]
    current = ROOT / device["live_run"] if device.get("live_run") else None
    if current is not None and (current / "preflight.json").is_file() and not (current / "wifi-pins.json").is_file():
        tx.write_new(current / "wifi-pins.json", (ROOT / device["plan_run"] / "wifi-pins.json").read_bytes())
    if current is not None and (current / "deployment-state.json").is_file():
        state = tx.Journal(current, tx.load_recovery(current)).load()
        if state["phase"] == "installed":
            # A completed journal also survives a host exit before the receipt was written.
            receipt = current / "install-result.json"
            if not receipt.is_file():
                tx.write_new(receipt, tx.canonical({
                    "result": "candidate_installed", "readback": state["readback"], "boot": state["boot"],
                    "hardware_acceptance": "pending",
                }))
            device.pop("recovery", None)
            return installed_result(device, publish)
        if state["phase"] in tx.RECOVERY_PHASES and state["phase"] != "restored":
            restore(manifest, log)
            publish()
        current = None
    if current is None or not (current / "preflight.json").is_file():
        capture = log.parent / "before-install"
        capture.mkdir()
        identity = capture_identity(device["port"], 16, capture, expected_device=device["device_id"],
                                    expected_app=device["baseline_app_elf_sha256"])
        if identity["usb_key"] != device["usb_key"]:
            raise ValueError("head USB device differs from the earlier preflight")
        current = allocate(manifest, "live")
        # Preparation reads the board. Keep the last recovery authoritative until
        # the new transaction has a complete plan, before any App write starts.
        invoke(["prepare-live", "--run", current.name, "--from-run", Path(device["plan_run"]).name], log)
    if not (current / "wifi-pins.json").is_file():
        tx.write_new(current / "wifi-pins.json", (ROOT / device["plan_run"] / "wifi-pins.json").read_bytes())
    if relative(current) != device.get("live_run"):
        if device.get("recovery"):
            device.setdefault("previous_recoveries", []).append({
                "recovery": device.pop("recovery"), "installation": device.pop("installation", None),
            })
        device["live_run"] = relative(current)
        publish()
    invoke(["install", "--run", current.name, "--defer-display-check"], log)
    device.pop("recovery", None)
    return installed_result(device, publish)


def step(manifest, build, stage_id, run, log, publish):
    device = manifest["device"]
    if stage_id == "device-plan":
        target = allocate(manifest, "plan")
        if device.get("plan_run"):
            previous = ROOT / device["plan_run"]
            if (previous / "preflight.json").is_file() and (previous / "wifi-pins.json").is_file():
                target = previous
        device["plan_run"] = relative(target)
        publish()
        if not target.exists():
            baseline = Path(device["baseline_run"]).relative_to("tmp")
            invoke(["prepare", "--run", target.name, "--profile", device["profile"],
                    "--baseline-run", baseline.as_posix(), "--rollback-edition", device["rollback_edition"],
                    "--paired-baseline"], log)
        else:
            invoke(["check", "--run", target.name], log)
        pins = json.loads((target / "wifi-pins.json").read_bytes())
        reviewed = ReviewedTrial(ROOT, pins)
        reviewed.check_build_evidence()
        plan = reviewed.check_plan(tx.load(target))
        if (pins["app_elf_sha256"] != device["candidate_app_elf_sha256"]
                or pins["identity_sha256"] != device["identity_sha256"]
                or app_elf(plan.snapshot[tx.START:tx.START + plan.metadata["original_bytes"]])
                != device["baseline_app_elf_sha256"]):
            raise ValueError("prepared installation differs from the task")
        device["candidate_build_report_sha256"] = pins["build_report_sha256"]
        publish()
        return {"result": "passed", "plan_id": plan.id, "run": relative(target),
                "write": json.loads((target / "preflight.json").read_bytes())["write"]}
    if stage_id == "device-preflight":
        result = capture_identity(device["port"], 16, run, expected_device=device["device_id"],
                                  expected_app=device["baseline_app_elf_sha256"])
        device["usb_key"] = result["usb_key"]
        device["preflight_boot_id"] = result["hello"]["boot_id"]
        publish()
        return result
    if stage_id == "device-install":
        return install(manifest, log, publish)
    if stage_id == "device-reconnect":
        installed_record(device)
        result = capture_identity(device["port"], 16, run, expected_device=device["device_id"],
                                  expected_app=device["candidate_app_elf_sha256"])
        if result["usb_key"] != device["usb_key"]:
            raise ValueError("reconnected USB hardware differs from the preflight")
        if device.get("observed_boot_id") != result["hello"]["boot_id"]:
            from scripts.dev_task_verify import archive
            archive(device)
            device.pop("automatic_result", None)
        device["observed_boot_id"] = result["hello"]["boot_id"]
        publish()
        return result
    if stage_id == "device-regression":
        installed, plan, receipt = installed_record(device)
        if build.get("display_lab"):
            module = deployment_module()
            reviewed = ReviewedTrial(ROOT, json.loads((installed / "wifi-pins.json").read_bytes()))
            evidence = reviewed.check_build_evidence()
            result = module.verify_display(installed, reviewed, evidence, require_install_boot=False)
            report = json.loads(Path(result["report"]).read_bytes())
        else:
            from scripts.display_menu_observation import capture_observation
            observation_run = run / "observation"
            observation_run.mkdir()
            report = capture_observation(device["port"], 16, observation_run,
                                         expected_app=device["candidate_app_elf_sha256"],
                                         expected_device=device["device_id"],
                                         expected_boot=device["observed_boot_id"])
            result = {"result": "passed" if report["result"] == "observed" else "failed",
                      "report": str(observation_run / "report.json")}
        device["regression_report"] = relative(Path(result["report"]))
        device["regression_report_sha256"] = digest(Path(result["report"]))
        publish()
        observed = (report.get("device_id"), report.get("app_elf_sha256"), report.get("boot_id"))
        expected = (device["device_id"], device["candidate_app_elf_sha256"], device["observed_boot_id"])
        if result.get("reason") == "interrupted" or report.get("result") == "interrupted" or (
                observed[:2] == expected[:2] and observed[2] and observed[2] != expected[2]):
            reconnect = next(stage for stage in manifest["stages"] if stage["id"] == "device-reconnect")
            reconnect["state"] = "pending"
            raise ValueError("the device rebooted, reconnect this candidate before rerunning its checks")
        if result["result"] != "passed" or observed != expected:
            raise ValueError("device regression is incomplete or belongs to another boot, reconnect and retry")
        device["automatic_result"] = "passed"
        publish()
        return {"result": "passed", "plan_id": plan.id, "device_id": device["device_id"],
                "app_elf_sha256": device["candidate_app_elf_sha256"],
                "boot_id": device["observed_boot_id"], "report": device["regression_report"]}
    raise ValueError(f"unknown device stage: {stage_id}")
