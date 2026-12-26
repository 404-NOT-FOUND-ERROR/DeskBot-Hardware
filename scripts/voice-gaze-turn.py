#!/usr/bin/env python3
"""Capture or replay one USB voice-gaze trial using an existing firmware build."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from time import monotonic

from build_log import ROOT, new_run, write_json

sys.path.insert(0, str(ROOT))
from protocol.voice_gaze_turn import SIDES, VoiceGazeObservation, summarize


def capture(port, seconds, observation, log):
    from scripts.display_menu_observation import open_observation_port

    printed_identity = False
    observation.link("connected", port, "passive_voice_gaze_capture")
    with open_observation_port(port) as (device, same_port), log.open("wb") as raw:
        print(f"Listening on {port} for {seconds}s · {log}", flush=True)
        deadline = monotonic() + seconds
        next_check = 0
        while (now := monotonic()) < deadline and not observation.problem:
            if now >= next_check:
                if not same_port():
                    observation.problem = "usb_identity_changed"
                    break
                next_check = now + 1
            chunk = device.read(4096)
            raw.write(chunk)
            observation.feed(chunk)
            if observation.identity and not observation.problem and not printed_identity:
                printed_identity = True
                print("Device and App matched · " + observation.identity["boot_id"], flush=True)


def replay(path, observation):
    observation.link("connected", reason="voice_gaze_replay")
    with path.open("rb") as raw:
        while (chunk := raw.read(4096)) and not observation.problem:
            observation.feed(chunk)


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    listen = actions.add_parser("capture", help="read from an explicit DeskBot USB port")
    listen.add_argument("--port", required=True)
    listen.add_argument("--seconds", type=int, default=40)
    saved = actions.add_parser("replay", help="analyze a saved raw serial log")
    saved.add_argument("--log", type=Path, required=True)
    saved.add_argument("--base-log", type=Path, help="C61 serial log from this same isolated trial")
    saved.add_argument("--physical", choices=("pending", "passed", "failed"), default="pending")
    saved.add_argument("--note", default="", help="describe the eyes and actual motion seen in this trial")
    saved.add_argument("--output", type=Path, help="write the replay report to this JSON file")
    for action in (listen, saved):
        action.add_argument("--app", required=True, help="full App ELF SHA-256 from the build report")
        action.add_argument("--side", choices=SIDES, help="physical speaker position relative to the face")

    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-f0-9]{64}", args.app):
        parser.error("--app requires the complete lowercase App ELF SHA-256")
    if args.action == "capture":
        if not re.fullmatch(r"COM[1-9][0-9]{0,3}", args.port) or not 12 <= args.seconds <= 600:
            parser.error("use an explicit COM port and a duration of 12–600 seconds")
    elif args.physical != "pending" and (not args.side or not args.note.strip()):
        parser.error("--physical passed/failed needs --side and a note from the same trial")
    if args.action == "replay" and args.base_log and not args.side:
        parser.error("--base-log needs --side and a log from that trial")

    output = getattr(args, "output", None)
    base_path = getattr(args, "base_log", None)
    if output:
        sources = {path.resolve() for path in (args.log, base_path) if path}
        if sources.intersection((output.resolve(), output.with_suffix(".tmp").resolve())):
            parser.error("--output and its temporary file must be separate from the source logs")
    run = (output.parent if output else
           new_run("device-observations", "voice-gaze-" + (args.side or args.action)))
    observation = VoiceGazeObservation(args.app)
    log = run / "serial.log" if args.action == "capture" else args.log.resolve()
    report_path = output or run / "report.json"
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with ExitStack() as resources:
        try:
            if args.action == "capture":
                capture(args.port, args.seconds, observation, log)
                base = None
            else:
                base = resources.enter_context(base_path.open("rb")) if base_path else None
                replay(log, observation)
        except (OSError, ValueError, KeyboardInterrupt) as error:
            observation.problem = "interrupted" if isinstance(error, KeyboardInterrupt) else "observation_unavailable"
            observation_error = str(error)
            base = None
        else:
            observation_error = None

        report = summarize(observation, args.side, base_lines=base,
                           physical_status=getattr(args, "physical", "pending"),
                           physical_note=getattr(args, "note", ""))
    report.update(expected_app_elf_sha256=args.app, evidence={"body_log": str(log),
                            "base_log": str(base_path.resolve()) if base_path else None},
                  capture_mode=args.action, port=getattr(args, "port", None),
                  started_at=started, finished_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  observation_error=observation_error)
    write_json(report_path, report)
    print(f"{report['result']} · {report['first_missing_step'] or 'complete'}"
          f" · {report['reason']} · {report_path}")
    return 1 if report["result"] in ("failed", "inconclusive") else 0


if __name__ == "__main__":
    raise SystemExit(main())
