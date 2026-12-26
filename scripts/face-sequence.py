"""Replay real expressions and retain one receipt pair per request on the verified head."""
from datetime import datetime, timezone
import argparse
import datetime as dt
import importlib.util
import json
from pathlib import Path
from queue import Queue
import runpy
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def replay(device, folder):
    import serial
    from serial.tools import list_ports
    from protocol.studio_control_link import expression_request_id
    import protocol.studio_control_link as control_link

    spec = importlib.util.spec_from_file_location("procedural_observer", ROOT / "tools/observe-studio-body-e3c.py")
    observer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(observer)
    control_link.INTERVAL_MS = 255
    open_console = observer.console.open_console

    def fast_console(*args):
        connection = open_console(*args)
        connection.timeout = .002
        return connection

    observer.console.open_console = fast_console
    expected = device["candidate_app_elf_sha256"]
    key = next((p["key"] for p in observer.console.ports(list_ports) if p["port"] == device["port"]), None)
    if not key or key != device["usb_key"]:
        raise ValueError("USB connection differs from the task")
    folder.mkdir()
    print(folder.relative_to(ROOT), flush=True)
    sequence = (("idle", 3), ("happy", 4), ("surprised", 4), ("thinking", 4),
                ("neutral", 2), ("happy", .01), ("surprised", .01), ("thinking", .01),
                ("neutral", 3), ("listening", 5), ("neutral", 5), ("idle", 3))
    commands = Queue(maxsize=1)
    started = time.monotonic()
    next_play = started + 3
    count = 0
    pending = None
    enabled = finished = False
    boot = None
    def record(file, value):
        file.write(value + "\n")
        file.flush()
    class LoggedObservation(observer.Observation):
        def _line(self, raw):
            record(log, dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec="milliseconds") + "\t" + raw.decode("utf-8", "replace").rstrip())
            super()._line(raw)
    observer.Observation = LoggedObservation
    def emit(row):
        nonlocal enabled, pending, count, next_play, finished, boot
        observed, state = row["observation"], row["control"]
        if observed["connection"]["status"] == "busy":
            raise RuntimeError("COM4 is busy")
        hello = observed["identity"]["hello"] if observed["identity"]["status"] == "confirmed" else None
        if not hello:
            if enabled:
                raise RuntimeError("Verified identity lost")
            return
        if hello["firmware"]["app_elf_sha256"] != expected:
            raise RuntimeError("Device App differs from the installed candidate")
        if hello["device_id"] != device["device_id"] or hello["boot_id"] != device["observed_boot_id"]:
            raise RuntimeError("Device or boot differs from the tool-page measurement")
        if boot is None:
            boot = hello["boot_id"]
            record(events, json.dumps(dict(event="identity", hello=hello)))
        elif boot != hello["boot_id"]:
            raise RuntimeError("Device rebooted")
        def send(operation):
            command = dict(operation=operation, command_id="probe-" + uuid.uuid4().hex,
                           connection_id=state["connection_id"], target_id=hello["device_id"],
                           boot_id=boot, session_id=state["session_id"])
            commands.put_nowait((command, int(time.monotonic()*1000)))
            request = expression_request_id(command)
            record(events, json.dumps(dict(event="request", semantic=operation, request_id=request)))
            return request
        if not enabled:
            send("enable")
            enabled = True
            return
        now = time.monotonic()
        if pending:
            receipts = [r for r in state["receipts"] if r["request_id"] == pending]
            if any(r["status"] not in ("accepted", "dispatched") for r in receipts):
                raise RuntimeError(str(receipts))
            local = state.get("local_result")
            command = state.get("last_command")
            if local and local.get("request_id") == pending:
                record(events, json.dumps(dict(event="local_result", data=local)))
                raise RuntimeError(str(local))
            if command and command["operation"] == sequence[count][0] and command["status"] == "rejected":
                record(events, json.dumps(dict(event="host_rejected", data=command)))
                if command["reason"] not in ("request_not_ready", "request_expired"):
                    raise RuntimeError(str(command))
                pending = None
                next_play = now + .25
                return
            if [r["status"] for r in receipts] == ["accepted", "dispatched"]:
                name, hold = sequence[count]
                record(events, json.dumps(dict(event="dispatched", semantic=name, receipts=receipts)))
                print("Dispatched", count + 1, name, flush=True)
                pending = None
                count += 1
                next_play = now + hold
            return
        if now >= next_play:
            if count == len(sequence):
                finished = True
            elif state["can_submit"]:
                pending = send(sequence[count][0])
    with (folder / "console.log").open("x", encoding="utf-8") as log, (folder / "events.jsonl").open("x", encoding="utf-8") as events:
        observer.watch(serial, list_ports, device["port"], key, emit, commands,
                       stop=lambda: finished or time.monotonic() - started > 90, trace=lambda row: record(events, json.dumps(row)))
        result = dict(expected_app_elf=expected, boot_id=boot, dispatched=count,
                      total=len(sequence), complete=finished, seconds=time.monotonic()-started)
        (folder / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result), flush=True)
        if not finished:
            raise RuntimeError("Sequence incomplete")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    args = parser.parse_args()
    task = runpy.run_path(str(ROOT / "scripts/dev-task.py"))
    from scripts import dev_task_device, dev_task_verify
    from scripts.build_log import WORK, write_json
    path = task["manifest_path"](args.task)
    with task["claim_run"](path):
        manifest = task["load_manifest"](path)
        task["task_build"](manifest)
        device = manifest["device"]
        run = dev_task_verify.check_install(device)
        dev_task_verify.check_saved(device)
        if device.get("automatic_result") != "passed" or not device.get("observed_boot_id"):
            raise ValueError("finish the device regression before replaying the face sequence")
        folder = run / ("face-sequence-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"))
        with task["claim_run"](path, lock_path=WORK / "device-COM4.lock"):
            with dev_task_device.port_access(manifest, lambda: write_json(path, manifest)):
                replay(device, folder)


if __name__ == "__main__":
    main()
