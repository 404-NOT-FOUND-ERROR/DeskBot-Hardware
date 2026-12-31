#!/usr/bin/env python3
"""Bind a DeskBot build, installation, automatic checks, and manual acceptance."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[1]
SHA256 = re.compile(r"^[0-9a-f]{64}$")
sys.path.insert(0, str(ROOT))

from protocol import studio_app_deployment as app
from protocol.studio_app_deployment import matches_readback
from protocol.wifi_trial_deployment import app_elf
from scripts.build_log import write_json
from scripts.display_menu_observation import BASE_STEPS, LATENCY_STEPS, TOOL_STEPS
from scripts.motion_preview import DRAW_SOURCE_PATHS


DISPLAY_STEPS = {"basic": BASE_STEPS, "tools": TOOL_STEPS, "latency": LATENCY_STEPS}
MOTION_HEADER = "main/boards/esp_vocat/studio_procedural_motion.h"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def artifact(build: dict, name: str) -> tuple[dict, Path]:
    record = build.get("artifacts", {}).get(name)
    if not isinstance(record, dict) or not record.get("path"):
        raise ValueError(f"build report is missing artifact {name}")
    path = Path(record["path"])
    if not path.is_absolute():
        path = ROOT / path
    return record, path


def add_check(checks: list[dict], name: str, passed: bool, detail: str) -> None:
    checks.append({"name": name, "result": "passed" if passed else "failed", "detail": detail})


def add_result(checks: list[dict], name: str, result: str, detail: str) -> None:
    checks.append({"name": name, "result": result, "detail": detail})


def matches_artifact(path: Path, record: dict) -> bool:
    return (path.is_file() and path.stat().st_size == record.get("bytes")
            and sha256(path) == record.get("sha256"))


def check_procedural_face_generation(
    build_path: Path, build: dict, archived_build: dict, checks: list[dict],
) -> str | None:
    enabled = build.get("procedural_face") is True
    archived_enabled = archived_build.get("procedural_face") is True
    generation = build.get("procedural_face_generation")
    archived_generation = archived_build.get("procedural_face_generation")
    if not (enabled or archived_enabled or generation is not None or archived_generation is not None):
        return None

    check = "procedural_face_generation_binding"
    sources = archived_build.get("source_sha256")
    compiled_hash = sources.get(MOTION_HEADER) if isinstance(sources, dict) else None
    if not (enabled and archived_enabled and isinstance(compiled_hash, str)
            and SHA256.fullmatch(compiled_hash)):
        add_check(checks, check, False, "Archived feature flag or staged motion header hash differs")
        return None

    if generation is None and archived_generation is None:
        add_result(checks, check, "not_recorded", "Historical build retains the staged motion header hash")
        return compiled_hash
    if not isinstance(generation, dict) or generation != archived_generation:
        add_check(checks, check, False, "The build and archived generation records differ")
        return compiled_hash

    for field, path in (("input", "assets/procedural-face/motion.json"),
                        ("generator", "scripts/build-procedural-face.py")):
        record = generation.get(field)
        digest = record.get("sha256") if isinstance(record, dict) else None
        if not isinstance(digest, str) or not SHA256.fullmatch(digest) or record.get("path") != path:
            add_check(checks, check, False, f"Invalid motion generation {field} record")
            return compiled_hash

    header = build_path.with_name(Path(MOTION_HEADER).name)
    summary = build_path.with_name("procedural-face-generation.json")
    output = generation.get("output")
    theme = generation.get("character")
    role_match = True
    draw_sources_match = True
    if theme is not None:
        expected_id = f"deskbot.{theme}"
        header_text = header.read_text(encoding="utf-8")
        role_match = (
            theme in ("cowboy", "vampire")
            and generation.get("character_id") == expected_id
            and re.findall(r"^#define DESKBOT_IS_VAMPIRE ([01])$", header_text, re.M)
                == [str(int(theme == "vampire"))]
            and re.findall(r'^#define DESKBOT_CHARACTER_ID "([a-z0-9.]+)"$', header_text, re.M)
                == [expected_id]
        )
    renderer_inputs = [("input", "assets/procedural-face/motion.json"),
                       ("generator", "scripts/build-procedural-face.py")]
    if theme is not None:
        renderer_inputs.extend((("renderer", "main/boards/esp_vocat/character_raster.inc"),
                                ("speech_adapter", "main/boards/esp_vocat/studio_voice_mouth.h")))
        draw_source = generation.get("draw_source")
        draw_sources_match = (
            isinstance(draw_source, dict)
            and set(draw_source) == set(DRAW_SOURCE_PATHS)
            and all(isinstance(draw_source.get(key), dict)
                    and draw_source[key].get("path") == path
                    and SHA256.fullmatch(str(draw_source[key].get("sha256", "")))
                    and draw_source[key]["sha256"] == sources.get(path)
                    for key, path in DRAW_SOURCE_PATHS.items())
        )
    sources_match = all(
        isinstance(generation.get(field), dict)
        and generation[field].get("sha256") == sources.get(path)
        for field, path in renderer_inputs
    )
    passed = (
        generation.get("schema") == "deskbot.procedural_face_generation/v1"
        and role_match
        and draw_sources_match
        and sources_match
        and isinstance(output, dict)
        and output.get("sha256") == compiled_hash
        and matches_artifact(header, output)
        and summary.is_file()
        and load_json(summary) == {key: value for key, value in generation.items() if key != "summary_path"}
    )
    if not passed:
        add_check(checks, check, False, "Generation summary or retained header differs from the build record")
    else:
        add_check(checks, check, True, "Generation summary and retained header match the archived build")
    return compiled_hash


def matches_face_dispatches(path: Path, *, device_id: str, boot_id: str,
                            elf_hash: str, total: int) -> bool:
    identities = []
    requests = {}
    dispatched = set()
    if not path.is_file():
        return False
    with path.open(encoding="utf-8") as events:
        for line in events:
            row = json.loads(line)
            if row["event"] == "identity":
                hello = row["hello"]
                identities.append((hello["device_id"], hello["boot_id"], hello["firmware"]["app_elf_sha256"]))
            elif row["event"] == "request" and row["semantic"] != "enable":
                request_id = row["request_id"]
                if not request_id or request_id in requests:
                    return False
                requests[request_id] = row["semantic"]
            elif row["event"] == "dispatched":
                receipts = row["receipts"]
                if [receipt["status"] for receipt in receipts] != ["accepted", "dispatched"]:
                    return False
                request_id = receipts[0]["request_id"]
                if (request_id not in requests or request_id in dispatched
                        or requests[request_id] != row["semantic"]
                        or any(receipt["request_id"] != request_id or receipt["target_id"] != device_id
                               or receipt["boot_id"] != boot_id or receipt["source"] != "device"
                               or receipt["correlated"] is not True for receipt in receipts)):
                    return False
                dispatched.add(request_id)
    return identities == [(device_id, boot_id, elf_hash)] and requests.keys() == dispatched and len(dispatched) == total


def build_evidence(build_path: Path, install_run: Path, display_path: Path,
                   face_sequence_path: Path, screen_status: str, voice_status: str,
                   alarm_status: str | None = None) -> dict:
    build = load_json(build_path)
    pins = load_json(install_run / "wifi-pins.json")
    install = load_json(install_run / "install-result.json")
    plan = app.load(install_run)
    install_state = app.Journal(install_run, plan).load() or {}
    preflight = load_json(install_run / "preflight.json")
    display = load_json(display_path)
    face_sequence = load_json(face_sequence_path)

    checks = []
    elf_hash = build.get("app_elf_sha256")
    app_record, app_path = artifact(build, "xiaozhi.bin")
    app_hash = app_record.get("sha256")
    elf_record, elf_path = artifact(build, "xiaozhi.elf")
    build_record, archived_build_path = artifact(build, "report.json")
    candidate_build_hash = sha256(archived_build_path)
    plan_id = plan.id
    boot = install.get("boot", {})
    hello = boot.get("hello", {})
    device_id, boot_id = hello.get("device_id"), hello.get("boot_id")
    readback = install.get("readback", {})
    rollback_edition = pins.get("rollback_edition")
    backup_path = install_run / "rollback-app-union.bin"
    backup_hash = plan.metadata["rollback_sha256"]
    original = plan.rollback[:plan.metadata["original_bytes"]]
    rollback_app_hash = app.sha(original)
    face_events_path = face_sequence_path.with_name("events.jsonl")
    expected_steps = DISPLAY_STEPS.get(display.get("suite"), ())
    steps = display.get("steps", [])
    face_total = face_sequence.get("total")
    display_boot_id = display.get("boot_id")

    add_check(checks, "build_completed",
              build.get("schema") == "deskbot.idf_build/v1"
              and build.get("profile") == "body-n32r16"
              and build.get("exit_code") == 0
              and build.get("stage") == "verification"
              and isinstance(elf_hash, str) and bool(SHA256.fullmatch(elf_hash)),
              f"{build.get('run')} · exit {build.get('exit_code')} · {build.get('stage')}")
    add_check(checks, "build_artifacts_match_report",
              elf_record.get("sha256") == elf_hash
              and build_record.get("sha256") == candidate_build_hash
              and archived_build_path.stat().st_size == build_record.get("bytes")
              and matches_artifact(app_path, app_record)
              and matches_artifact(elf_path, elf_record),
              "App and ELF files match the archived build report")
    motion_hash = check_procedural_face_generation(
        build_path, build, load_json(archived_build_path), checks,
    )
    install_artifacts_match = (
        pins.get("app_elf_sha256") == elf_hash
        and app_elf(plan.image) == elf_hash
        and pins.get("candidate_sha256") == plan.metadata["candidate_sha256"] == app_hash
        and pins.get("candidate_bytes") == plan.metadata["candidate_bytes"] == app_record.get("bytes")
        and pins.get("identity_sha256") == plan.metadata["identity_sha256"]
    )
    add_check(checks, "installation_pins_match_build_artifacts",
              install_artifacts_match,
              "Installation App and ELF fingerprints match the candidate")
    if pins.get("build_report_sha256") == candidate_build_hash:
        add_result(checks, "build_report_binding", "passed",
                   "Installation transaction pins this exact archived build report")
    elif install_artifacts_match:
        add_result(checks, "build_report_binding", "same_artifact",
                   "Build report differs, while installed App and ELF fingerprints match")
    else:
        add_result(checks, "build_report_binding", "failed",
                   "Build report and installed firmware artifact fingerprints differ")
    add_check(checks, "installation_readback_and_boot",
              install.get("result") == "candidate_installed"
              and matches_readback(plan, readback)
              and boot.get("firmware_matches_candidate") is True
              and boot.get("hardware_matches_target") is True
              and boot.get("normal_boot") is True
              and boot.get("periodic_identity_verified") is True
              and bool(device_id) and bool(boot_id)
              and hello.get("firmware", {}).get("app_elf_sha256") == elf_hash,
              "App, protected Flash, NVS, board, and boot identity passed readback")
    add_check(checks, "installation_transaction_matches",
              install_state.get("phase") == "installed"
              and preflight.get("plan_id") == plan_id
              and install_state.get("boot") == boot
              and install_state.get("readback") == readback,
              f"Plan {plan_id} · boot {boot_id}")
    add_check(checks, "display_regression_matches",
              display.get("result") == "passed"
              and display.get("app_elf_sha256") == elf_hash
              and display.get("plan_id") == plan_id
              and display.get("device_id") == device_id
              and isinstance(display_boot_id, str) and bool(display_boot_id)
              and display.get("install_boot_id") == boot_id
              and bool(expected_steps)
              and [step.get("step") for step in steps] == [step[0] for step in expected_steps]
              and all(step.get("result") in ("observed", "already_idle") and step.get("boot_id") == display_boot_id
                      and step.get("samples", 0) > 0 and step.get("display_errors") == 0
                      and step.get("uncompleted_tiles") == 0 for step in steps),
              f"{display.get('suite')} · {len(steps)} steps · same device, installation and observed boot")
    add_check(checks, "face_sequence_matches",
              face_sequence.get("expected_app_elf") == elf_hash
              and face_sequence.get("boot_id") == display_boot_id
              and face_sequence.get("complete") is True
              and type(face_total) is int and face_total > 0
              and face_sequence.get("dispatched") == face_total
              and matches_face_dispatches(face_events_path, device_id=device_id, boot_id=display_boot_id,
                                          elf_hash=elf_hash, total=face_total),
              f"{face_sequence.get('dispatched')}/{face_total} requests · same device and observed boot")
    add_check(checks, "rollback_reference_retained",
              bool(rollback_edition)
              and rollback_app_hash == pins.get("original_sha256")
              and len(original) == pins.get("original_bytes")
              and preflight.get("rollback_target") == rollback_edition
              and preflight.get("rollback_sha256") == backup_hash,
              f"{rollback_edition} · backup {backup_hash}")

    automatic_passed = all(check["result"] in ("passed", "same_artifact") for check in checks)
    manual = {"screen": screen_status, "three_round_voice": voice_status}
    if alarm_status is not None:
        manual["alarm_management"] = alarm_status
    if "failed" in manual.values():
        acceptance = "failed"
    elif all(value == "passed" for value in manual.values()):
        acceptance = "passed" if automatic_passed else "failed"
    else:
        acceptance = "pending"

    return {
        "schema": "deskbot.mainline_evidence/v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "result": "passed" if automatic_passed else "failed",
        "acceptance": acceptance,
        "candidate": {
            "build_run": build.get("run"),
            "build_report": build_path.resolve().relative_to(ROOT).as_posix(),
            "profile": build.get("profile"),
            "board": build.get("board"),
            "app_sha256": app_hash,
            "app_bytes": app_record.get("bytes"),
            "app_elf_sha256": elf_hash,
            "archived_build_report_sha256": candidate_build_hash,
            "source_sha256": build.get("source_sha256"),
            "options": {name: build.get(name, False) for name in ("procedural_face", "display_lab", "frame_deadline")},
            "effective_config": build.get("effective_config"),
            "lock_sha256": build.get("lock_sha256"),
            "compiled_replacements": build.get("compiled_replacements"),
            "layout": build.get("layout"),
            "resources": build.get("resources"),
            "procedural_face_generation": build.get("procedural_face_generation"),
            "compiled_procedural_face_motion_sha256": motion_hash,
        },
        "installation": {
            "run": install_run.resolve().relative_to(ROOT).as_posix(),
            "edition": pins.get("edition"),
            "plan_id": plan_id,
            "pinned_build_report_sha256": pins.get("build_report_sha256"),
            "device_id": device_id,
            "boot_id": boot_id,
            "readback": readback,
            "rollback": {
                "edition": rollback_edition,
                "app_sha256": rollback_app_hash,
                "app_elf_sha256": app_elf(original),
                "backup_file": backup_path.resolve().relative_to(ROOT).as_posix(),
                "backup_sha256": backup_hash,
                "same_app_as_candidate": rollback_app_hash == app_hash,
            },
        },
        "automatic_checks": {
            "result": "passed" if automatic_passed else "failed",
            "boot_id": display_boot_id,
            "checks": checks,
        },
        "manual_acceptance": manual,
        "evidence": {
            "install_result": (install_run / "install-result.json").resolve().relative_to(ROOT).as_posix(),
            "display_regression": display_path.resolve().relative_to(ROOT).as_posix(),
            "face_sequence": face_sequence_path.resolve().relative_to(ROOT).as_posix(),
            "face_dispatches": face_events_path.resolve().relative_to(ROOT).as_posix(),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-report", type=Path, required=True, help="top-level idf-build report.json")
    parser.add_argument("--install-run", type=Path, required=True, help="installed transaction directory")
    parser.add_argument("--display-report", type=Path, required=True, help="automatic display regression report")
    parser.add_argument("--face-sequence", type=Path, required=True, help="automatic expression sequence report")
    parser.add_argument("--screen-status", choices=("pending", "passed", "failed"), default="pending")
    parser.add_argument("--voice-status", choices=("pending", "passed", "failed"), default="pending")
    parser.add_argument("--alarm-status", choices=("pending", "passed", "failed"),
                        help="manual single-shot, daily, mode-switch and due-time alarm test")
    parser.add_argument("--output", type=Path, help="summary JSON output path")
    args = parser.parse_args()

    try:
        report = build_evidence(
            args.build_report.resolve(strict=True),
            args.install_run.resolve(strict=True),
            args.display_report.resolve(strict=True),
            args.face_sequence.resolve(strict=True),
            args.screen_status,
            args.voice_status,
            args.alarm_status,
        )
        output = (args.output or args.build_report.parent / "mainline-evidence.json").resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        write_json(output, report)
    except (OSError, KeyError, ValueError, json.JSONDecodeError) as error:
        parser.error(str(error))

    print(f"{report['result']} | acceptance {report['acceptance']} | {output}")
    for check in report["automatic_checks"]["checks"]:
        if check["result"] in ("failed", "not_recorded"):
            print(f"{check['result'].upper()} {check['name']}: {check['detail']}")
    return 0 if report["result"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
