"""Export a portable release snapshot from a verified build, installation or recovery."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import dev_task_device, dev_task_verify
from scripts.build_log import ROOT, WORK
from scripts.feature_share import board_requirements, read_partition_map
from scripts.motion_preview import CHARACTER_INPUTS, DRAW_SOURCE_PATHS, clip_index, differences, digest
from scripts.performance_budget import ORDER

SCHEMA = "deskbot.release_candidate/v1"
TASK = WORK / "task-runs/task-rxni81y_/manifest.json"
SHAPE = ROOT / "artifacts/layered-face-20261124-r8/report.json"
TARGET = ROOT / "firmware/releases/esp_vocat_n32r16/target.json"
OUTPUT = ROOT / "docs/esp-design/release-candidate-20261224.json"
PERFORMANCE = OUTPUT.with_name(OUTPUT.name.replace("release-candidate", "performance"))
BOARD = "main/boards/esp_vocat/"
HEADER = "studio_procedural_motion.h"
RENDERER = BOARD + "studio_procedural_face.inc"
MANUAL = ("manual_screen", "manual_three_round_voice")
HOST = ("doctor", "face_checks", "voice_checks", "build", "artifact_check")
DEVICE = ("install", "reconnect", "automatic_regression", "performance", *MANUAL)
RESTORE_STATES = {"passed": "restored", "failed": "recovery-failed", "running": "recovery-running"}
TARGET_KEYS = ("id", "chip", "board", "flash_bytes", "psram_bytes", "assets", "minimum_app_headroom_bytes")


def relative(path):
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def load_json(path):
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"expected object: {path}")
    return value


def status(gates):
    if any(gates[k] == "failed" for k in MANUAL):
        return "installed-needs-review"
    if all(gates[k] == "passed" for k in MANUAL) and gates["performance"] == "passed":
        return "installed-accepted"
    if gates["performance"] == "failed":
        return "installed-needs-review"
    return "installed-awaiting-validation"


def archived(build_path, build):
    return load_json(build_path.parent / build["artifacts"]["report.json"]["archive_path"])


def checked_voice(build, sources):
    app = ROOT / "firmware/body/main/application.cc"
    if digest(app) != sources["main/application.cc"]:
        raise ValueError("请用这次编译的 application.cc 核对会话逻辑")
    code = app.read_text(encoding="utf-8")
    def body(name):
        return code.split("void Application::" + name + "(", 1)[-1].split("\n}", 1)[0]
    watchdog = body("CheckSpeechProgress")
    cleanup = body("CloseAudioChannel")
    udp = build["compiled_replacements"]["esp_udp.cc"]
    return dict(transport_component=udp["path"], transport_sha256=udp["sha256"],
                application_sha256=sources["main/application.cc"],
                session_watchdog=all(k in watchdog for k in ("speech_progress_watchdog_.TakeTimeout(", "CloseAudioChannel();")),
                session_cleanup=all(k in cleanup for k in ("audio_service_.SetReplySession(0);",
                                    "++audio_session_generation_;", "SetDeviceState(kDeviceStateIdle);")),
                evidence="docs/voice-handoff.md")


def projection(comparison):
    """Keep chart inputs and qualified focus references, omitting hardware IDs and unrelated observations."""
    keys = ("schema", "suite", "memory_floor", "display", "budget", "page_steps", "baseline_gaps")
    result = {key: comparison[key] for key in keys}
    if comparison.get("focused"):
        result["focused"] = comparison["focused"]
    for side in ("baseline", "candidate"):
        result[side] = {k: comparison[side][k] for k in ("boot_id", "app_elf_sha256", "display_regression")}
    result["page_presentations"] = [
        {key: row[key] for key in ("action", "application", "visit", "origin")} |
        {"timings_us": {key: row["timings_us"][key] for key in ("first_delay_us", "frame_delay_us")}}
        for row in comparison["page_presentations"]]
    result["face_modes"] = {mode: {"active_lcd_interval": row["active_lcd_interval"]}
                            for mode, row in comparison["face_modes"].items() if mode in ("idle", "listening", "speaking")}
    audio = comparison["reply_audio"]
    result["reply_audio"] = {"samples": audio["samples"], "metrics": {"first_write_ms": audio["metrics"]["first_write_ms"]}}
    return result


def performance_facts(comparison):
    budget = comparison["budget"]
    return dict(status=budget["status"], counts=budget["counts"], policy_sha256=budget["policy_sha256"],
                memory={key: row["candidate"] for key, row in comparison["memory_floor"].items()},
                idle_lcd=comparison["face_modes"]["idle"]["active_lcd_interval"]["candidate"],
                checks=len(budget["checks"]))


def compare_previous(device, backup, build, sources, index):
    version = device["rollback_edition"]
    if version != backup["edition"] or not re.fullmatch(r"build-[a-z0-9_]{8}", version):
        raise ValueError("请关联保留在本机的上一版构建编号")
    previous = WORK / "build-runs" / version / "report.json"
    old = load_json(previous)
    old_header = previous.with_name(HEADER)
    old_report = previous.parent / old["artifacts"]["report.json"]["archive_path"]
    old_sources = load_json(old_report)["source_sha256"]
    if (old["run"] != version or old["artifacts"]["xiaozhi.bin"]["sha256"] != backup["app_sha256"]
            or old["app_elf_sha256"] != backup["app_elf_sha256"]
            or device["baseline_app_elf_sha256"] != old["app_elf_sha256"]
            or digest(old_report) != old["artifacts"]["report.json"]["sha256"]
            or digest(old_header) != old_sources[BOARD + HEADER]
            or any(old["resources"][k] != build["resources"][k] for k in ("graph_sha256", "image_sha256"))):
        raise ValueError("备份 App、角色资源或动作表与上一版构建不一致")
    delta = differences(clip_index(old_header), index)
    delta.update(renderer_changed=any(old_sources.get(path) != sources.get(path)
                                      for path in [RENDERER, *(BOARD + name for name in CHARACTER_INPUTS.values())]),
                 app_bytes=build["artifacts"]["xiaozhi.bin"]["bytes"] - old["artifacts"]["xiaozhi.bin"]["bytes"],
                 routing_changed=old_sources["main/display/emote_display.cc"] != sources["main/display/emote_display.cc"])
    return delta


def recovery_snapshot(device, result):
    """Publish only the task's current recovery attempt. Never open the serial port."""
    record = device["recovery"]
    state = record["result"]
    if (state not in RESTORE_STATES or record["write_scope"] != "app-only"
            or record["run"] != device["live_run"]):
        raise ValueError("恢复记录与本次安装任务不一致")
    result["status"] = RESTORE_STATES[state]
    result["recovery"] = summary = dict(available=False, result=state, write_scope="app-only",
                                         rollback_edition=device["rollback_edition"])
    if state != "passed":
        return
    run = dev_task_device.folder(ROOT / record["run"])
    plan = dev_task_device.tx.load_recovery(run)
    journal = dev_task_device.tx.Journal(run, plan).load()
    checked = dev_task_device.restored_record(device, plan, journal)
    pins = load_json(run / "wifi-pins.json")
    assets = result["target"]["assets"]
    image = plan.snapshot[assets["offset"]:assets["offset"] + assets["bytes"]]
    if (any(record[k] != v for k, v in checked.items())
            or journal["boot"]["hello"]["device_id"] != device["device_id"]
            or checked["app_elf_sha256"] != device["baseline_app_elf_sha256"]
            or checked["app_sha256"] != pins["original_sha256"]
            or plan.metadata["candidate_sha256"] != result["build"]["app_sha256"]
            or pins["app_elf_sha256"] != result["build"]["app_elf_sha256"]
            or pins["build_report_sha256"] != result["sources"]["package_report_sha256"]
            or pins["rollback_edition"] != summary["rollback_edition"]
            or hashlib.sha256(image).hexdigest() != result["shape"]["image_sha256"]):
        raise ValueError("恢复记录与备份、装机包或设备身份不一致")
    if "report" in record:
        report = dev_task_verify.local(record["report"])
        if digest(report) != record["report_sha256"] or load_json(report) != checked:
            raise ValueError("恢复回执已变化")
    result["sources"]["recovery_journal_sha256"] = digest(run / "deployment-state.json")
    summary.update({k: checked[k] for k in ("boot_id", "app_elf_sha256", "app_sha256", "backup_sha256",
                                           "app_byte_equal", "static_outside_app_equal", "runtime_nvs_preserved")})


def export(task_path=TASK, shape_path=SHAPE, target_path=TARGET):
    task_tools = runpy.run_path(str(ROOT / "scripts/dev-task.py"))
    evidence = runpy.run_path(str(ROOT / "scripts/mainline-evidence.py"))
    manifest_hash = digest(task_path)
    task = task_tools["load_manifest"](task_path)
    build_path, build, verified = task_tools["task_build"](task)
    device = task.get("device")
    stages = {s["id"]: s for s in task["stages"]}
    if (task["module_id"] != "realtime-face" or any(stages[k]["state"] != "passed"
            for k in ("module-check", "doctor", "build", "artifact-check"))):
        raise ValueError("请先完成实时表情专项、预检、构建和产物核对")
    inner = archived(build_path, build)
    checks = []
    evidence["check_procedural_face_generation"](build_path, build, inner, checks)
    if not checks or any(c["result"] != "passed" for c in checks):
        raise ValueError("实时动作生成记录与编译输入不一致")
    sources = inner["source_sha256"]
    voice = checked_voice(build, sources)
    shape, target = map(load_json, (shape_path, target_path))
    resources = build["resources"]
    if (build["release_target"] != target or not build["procedural_face"] or not build["frame_deadline"]
            or shape.get("schema") != "deskbot.layered_face_build/v1"
            or any(resources[k] != shape[k] for k in ("image_sha256", "graph_sha256"))
            or (device and device["graph_sha256"] != shape["graph_sha256"])):
        raise ValueError("请核对 N32R16 目标、实时配置和配套形态版本")
    generation = build["procedural_face_generation"]
    gates = dict.fromkeys(HOST, "passed") | dict.fromkeys(DEVICE, "pending")
    result = {
        "schema": SCHEMA, "candidate_id": f"candidate-{build['run']}-{shape['binary_sha256'][:10]}",
        "task_run": task["run_id"], "status": "built",
        "build": {
            "run": build["run"], "recipe": build["recipe"]["id"], "profile": build["profile"],
            "source_revision": build["source_revision"], "idf_revision": build["idf_revision"],
            "app_sha256": build["artifacts"]["xiaozhi.bin"]["sha256"], "app_elf_sha256": build["app_elf_sha256"],
            "app_bytes": build["artifacts"]["xiaozhi.bin"]["bytes"], "app_headroom_bytes": build["app_headroom_bytes"],
            "report": relative(build_path), "frame_deadline": build["frame_deadline"], "artifact_count": verified["artifact_count"],
        },
        "target": {k: target[k] for k in TARGET_KEYS},
        "shape": {k: shape[k] for k in ("source_revision", "master_canvas", "canvas", "semantics", "binary_bytes",
                                        "binary_sha256", "package_bytes", "partition_free_bytes", "image_sha256",
                                        "graph_sha256", "required_capabilities")} |
                 dict(role_id=shape["role_ids"][0], format="DFM1", report=relative(shape_path),
                      preview=relative(shape_path.with_name("index.html"))),
        "motion": {k: generation[k] for k in ("performances", "semantic_count", "sparse_poses", "aliases",
                                              "transition_ms", "semantic_sha256")} |
                  dict(schema=generation.get("motion_schema", "deskbot.procedural_motion/v2"),
                       screen={"width": 360, "height": 360},
                       input_sha256=generation["input"]["sha256"], generator_sha256=generation["generator"]["sha256"],
                       compiled_header_sha256=generation["output"]["sha256"], renderer_sha256=sources[RENDERER],
                       mapping_sha256=sources["main/display/emote_display.cc"], index=clip_index(build_path.with_name(HEADER)), differences=None),
        "voice": voice, "gates": gates, "performance": None, "installation": None, "recovery": None,
        "sources": {"build_report_sha256": verified["build_report_sha256"],
                    "package_report_sha256": build["artifacts"]["report.json"]["sha256"],
                    "task_manifest_sha256": manifest_hash, "shape_report_sha256": digest(shape_path)},
    }
    if generation.get("motion_schema") == "deskbot.procedural_motion/v3":
        # Match the archived compiler input, never a theme from a later checkout.
        character = generation.get("character")
        header = build_path.with_name(HEADER).read_text(encoding="utf-8")
        flags = re.findall(r"^#define DESKBOT_IS_VAMPIRE ([01])$", header, re.M)
        character_id = f"deskbot.{character}"
        ids = re.findall(r'^#define DESKBOT_CHARACTER_ID "([a-z0-9.]+)"$', header, re.M)
        draw_source = generation.get("draw_source")
        if (character not in ("cowboy", "vampire") or generation.get("character_id") != character_id
                or flags != [str(int(character == "vampire"))] or ids != [character_id]
                or not isinstance(draw_source, dict) or set(draw_source) != set(DRAW_SOURCE_PATHS)
                or any(not isinstance(draw_source.get(key), dict)
                       or draw_source[key].get("path") != path
                       or draw_source[key].get("sha256") != sources.get(path)
                       for key, path in DRAW_SOURCE_PATHS.items())):
            raise ValueError("生成记录与编入固件的角色不一致")
        result["motion"].update(character=character, character_id=character_id,
                                draw_source=draw_source,
                                **{key: sources[BOARD + name] for key, name in CHARACTER_INPUTS.items()})
    chart = None
    if device and device.get("live_run"):
        # The task pins the outer IDF report. The installer pins its archived Wi-Fi report.
        if (device["candidate_build_report_sha256"] != result["sources"]["package_report_sha256"]
                or device["build_report_sha256"] != result["sources"]["build_report_sha256"]):
            raise ValueError("装机包或总构建报告与任务不一致")
        if device.get("recovery"):
            recovery_snapshot(device, result)
        else:
            if any(stages[k]["state"] != "passed" for k in dev_task_device.STAGES):
                raise ValueError("安装尚在进行，请从原任务接续安装或恢复")
            chart = installed_snapshot(result, task, stages, build_path, build, sources, evidence)
    elif device and (device.get("installation") or device.get("recovery")):
        raise ValueError("安装或恢复记录缺少对应事务")
    if digest(task_path) != manifest_hash:
        raise ValueError("任务已更新，请重新生成候选")
    validate(result, chart)
    return result, chart


def installed_snapshot(result, task, stages, build_path, build, sources, evidence):
    device, gates = task["device"], result["gates"]
    shape, assets = result["shape"], result["target"]["assets"]
    run = dev_task_verify.check_install(device)
    dev_task_verify.check_saved(device)
    checkpoint = device["verification"]
    basic = load_json(dev_task_verify.local(checkpoint["basic"]))
    comparison = load_json(dev_task_verify.local(checkpoint["comparison"]))
    observed = checkpoint["identity"]
    if (basic["result"] != "passed" or basic["suite"] != "basic"
            or any(basic[k] != observed[k] for k in observed)
            or [s["step"] for s in basic["steps"]] != [s[0] for s in evidence["DISPLAY_STEPS"]["basic"]]
            or any(s["result"] not in ("observed", "already_idle") or s["boot_id"] != observed["boot_id"]
                   or s["display_errors"] or s["uncompleted_tiles"] or not s["samples"] for s in basic["steps"])
            or comparison["device_id"] != observed["device_id"]
            or any(comparison["candidate"][k] != observed[k] for k in ("boot_id", "app_elf_sha256", "plan_id"))
            or comparison["candidate"]["display_regression"] != checkpoint["tools"]):
        raise ValueError("基础、工具回归与设备观测需要来自同一版、同次开机")
    seq = max(run.glob("face-sequence-*"), default=None)
    if not seq or not (seq / "result.json").is_file():
        raise ValueError("请先完成同次开机的表情序列")
    manual = device["manual_acceptance"]
    proof = evidence["build_evidence"](build_path, run, dev_task_verify.local(checkpoint["tools"]),
                                       seq / "result.json", manual["screen"], manual["three_round_voice"])
    if proof["result"] != "passed" or any(c["result"] != "passed" for c in proof["automatic_checks"]["checks"]):
        raise ValueError("同版核对未通过 " + ", ".join(c["name"] for c in proof["automatic_checks"]["checks"]
                                                 if c["result"] != "passed"))
    backup = proof["installation"]["rollback"]
    plan = evidence["app"].load_recovery(run)
    image = plan.snapshot[assets["offset"]:assets["offset"] + assets["bytes"]]
    if hashlib.sha256(image).hexdigest() != shape["image_sha256"]:
        raise ValueError("实机配套资源不匹配，需先核对 App 与 DFM1 资源的联合安装事务")
    diff = compare_previous(device, backup, build, sources, result["motion"]["index"])
    gates.update(install="passed", reconnect="passed", automatic_regression="passed",
                 manual_screen=manual["screen"], manual_three_round_voice=manual["three_round_voice"],
                 performance=comparison["budget"]["status"])
    result["motion"]["differences"] = diff
    result["status"] = status(gates)
    result["performance"] = performance_facts(comparison)
    result.update({
        "installation": {
            "task_run": task["run_id"], "port": device["port"], "plan_id": observed["plan_id"],
            "boot_id": observed["boot_id"], "install_boot_id": device["installation"]["boot_id"],
            "finished_at": stages["device-install"]["attempts"][-1]["finished_at"],
            "app_elf_sha256": observed["app_elf_sha256"], "app_sha256": plan.metadata["candidate_sha256"],
            "candidate_app_matches_build": device["candidate_app_elf_sha256"] == build["app_elf_sha256"],
            "installed_app_matches_candidate": proof["result"] == "passed",
            "pinned_package_report_sha256": device["candidate_build_report_sha256"],
            "readback_bytes": device["installation"]["readback"]["app_bytes"],
            "nvs_preserved": device["installation"]["readback"]["nvs_equal"],
            "resource_image_sha256": hashlib.sha256(image).hexdigest(), "resource_graph_sha256": device["graph_sha256"],
            "resource_partition_preserved": device["installation"]["readback"]["static_outside_app_equal"],
            "client_sync": "unchanged-role", "write_scope": "app-only",
            "basic_steps": len(basic["steps"]), "tool_steps": len(load_json(ROOT / checkpoint["tools"])["steps"]),
            "dispatches": load_json(seq / "result.json")["dispatched"], "replies": checkpoint["replies"],
        },
        "recovery": {
            "available": True, "command": f"python scripts/dev-task.py recover {task['run_id']}",
            "rollback_edition": device["rollback_edition"], "baseline_run": device["baseline_run"],
            "app_sha256": backup["app_sha256"], "app_elf_sha256": backup["app_elf_sha256"],
            "backup_sha256": backup["backup_sha256"], "write_scope": "app-only",
        },
    })
    result["sources"].update(sequence_sha256=digest(seq / "events.jsonl"),
                             readback_sha256=digest(run / "install-result.json"))
    return projection(comparison)


def validate(candidate, comparison=None):
    if candidate.get("schema") != SCHEMA:
        raise ValueError("release candidate schema mismatch")
    try:
        build, shape, motion = (candidate[k] for k in ("build", "shape", "motion"))
        board, gates, voice = (candidate[k] for k in ("target", "gates", "voice"))
        device, restore = candidate["installation"], candidate["recovery"]
        index = motion["index"]
        target = load_json(TARGET)
        if board != {key: target[key] for key in TARGET_KEYS}:
            raise ValueError("候选板型与实机目标不同")
        app = board_requirements(target, read_partition_map())["app"]
        if (shape["canvas"] != 360 or shape["format"] != "DFM1" or shape["semantics"] != motion["semantic_count"]
                or not 0 < shape["package_bytes"] <= board["assets"]["bytes"]
                or shape["package_bytes"] + shape["partition_free_bytes"] != board["assets"]["bytes"]
                or build["frame_deadline"] is not True or build["app_headroom_bytes"] < app["minimum_headroom_bytes"]
                or build["app_bytes"] + build["app_headroom_bytes"] != app["bytes"]
                or type(build["artifact_count"]) is not int or build["artifact_count"] <= 0):
            raise ValueError("请核对形态画布、帧调度和分区容量")
        if motion["schema"] == "deskbot.procedural_motion/v3" and (
                motion.get("character") not in ("cowboy", "vampire")
                or motion.get("character_id") != f"deskbot.{motion.get('character')}"
                or not CHARACTER_INPUTS.keys() <= motion.keys()
                or not isinstance(motion.get("draw_source"), dict)
                or set(motion["draw_source"]) != set(DRAW_SOURCE_PATHS)
                or any(not isinstance(motion["draw_source"].get(key), dict)
                       or motion["draw_source"][key].get("path") != path
                       or not re.fullmatch(r"[a-f0-9]{64}", str(motion["draw_source"][key].get("sha256", "")))
                       for key, path in DRAW_SOURCE_PATHS.items())
                or index["aliases"] != {"neutral": "idle", "sleepy": "tried"}):
            raise ValueError("请核对角色、轮廓绘制器、口型输入和语义别名")
        if (motion["schema"] not in ("deskbot.procedural_motion/v2", "deskbot.procedural_motion/v3")
                or motion["screen"] != {"width": 360, "height": 360}
                or motion["performances"] != len(index["clips"]) or motion["aliases"] != len(index["aliases"])
                or motion["semantic_count"] != motion["performances"] + motion["aliases"]
                or index["aliases"].get("sleepy") != "tried" or not set(index["aliases"].values()) <= index["clips"].keys()
                or index["clips"].keys() & index["aliases"].keys()
                or any(not re.fullmatch(r"[a-f0-9]{64}", sha) for sha in index["clips"].values())
                or motion["transition_ms"] <= 0 or motion["sparse_poses"] < 2 * motion["performances"]):
            raise ValueError("全实时动作表与语义或画布不一致")
        if (voice["session_watchdog"] is not True or voice["session_cleanup"] is not True
                or voice["transport_component"] != "deskbot-display/esp_udp.cc"):
            raise ValueError("语音交接证据不完整")
        if (not re.fullmatch(r"task-[a-z0-9_]{8}", candidate["task_run"])
                or not re.fullmatch(r"build-[a-z0-9_]{8}", build["run"])
                or candidate["candidate_id"] != f"candidate-{build['run']}-{shape['binary_sha256'][:10]}"
                or set(gates) != set(HOST + DEVICE) or any(gates[k] != "passed" for k in HOST)
                or build["profile"] != "body-n32r16" or build["recipe"] not in ("daily", "diagnostic", "offline-ci")
                or build["app_bytes"] <= 0):
            raise ValueError("任务、候选编号或构建证据不一致")
        if not all(re.fullmatch(r"[a-f0-9]{64}", value) for block in (
                candidate["sources"], shape, build, restore or {}, voice, motion, device or {})
                for key, value in block.items() if key.endswith("_sha256")):
            raise ValueError("候选摘要格式错误")
        for block, fields in (
            (build, ("app_sha256", "app_elf_sha256")),
            (candidate["sources"], ("build_report_sha256", "package_report_sha256", "task_manifest_sha256", "shape_report_sha256")),
            (motion, ("input_sha256", "compiled_header_sha256", "renderer_sha256", "mapping_sha256", "generator_sha256", "semantic_sha256")),
            (voice, ("transport_sha256", "application_sha256")),
            (shape, ("graph_sha256", "image_sha256", "binary_sha256")),
        ):
            if not set(fields) <= block.keys():
                raise ValueError("缺少候选摘要")
        if device is None:
            if (comparison is not None or candidate["performance"] is not None or motion["differences"] is not None
                    or any(gates[k] != "pending" for k in DEVICE)
                    or {"sequence_sha256", "readback_sha256"} & candidate["sources"].keys()):
                raise ValueError("非装机记录不能沿用候选的实测结果")
            if restore is None:
                if candidate["status"] != "built" or "recovery_journal_sha256" in candidate["sources"]:
                    raise ValueError("构建记录缺少对应设备证据")
            elif (restore["available"] is not False or "command" in restore
                  or restore["write_scope"] != "app-only" or not restore["rollback_edition"]
                  or candidate["status"] != RESTORE_STATES[restore["result"]]
                  or build["recipe"] == "offline-ci"):
                raise ValueError("恢复范围或任务状态不一致")
            elif restore["result"] == "passed":
                if (not re.fullmatch(r"boot-[0-9a-f]{32}", restore["boot_id"])
                        or not {"app_sha256", "app_elf_sha256", "backup_sha256"} <= restore.keys()
                        or "recovery_journal_sha256" not in candidate["sources"]
                        or any(restore[k] is not True for k in
                               ("app_byte_equal", "static_outside_app_equal", "runtime_nvs_preserved"))):
                    raise ValueError("恢复回执缺少原 App、重启、资源区或存档核对")
            elif "boot_id" in restore or "recovery_journal_sha256" in candidate["sources"]:
                raise ValueError("恢复尚未完成")
            return {"valid": True, "candidate_id": candidate["candidate_id"], "status": candidate["status"],
                    "manual_pending": list(MANUAL)}
        if (device["task_run"] != candidate["task_run"] or build["recipe"] == "offline-ci"
                or not {"sequence_sha256", "readback_sha256"} <= candidate["sources"].keys()
                or "recovery_journal_sha256" in candidate["sources"]
                or not {"app_sha256", "app_elf_sha256", "backup_sha256"} <= restore.keys()
                or not re.fullmatch(r"build-[a-z0-9_]{8}", restore["rollback_edition"])
                or not re.fullmatch(r"[a-f0-9]{64}", device["plan_id"])
                or not re.fullmatch(r"boot-[0-9a-f]{32}", device["install_boot_id"])
                or restore["available"] is not True or "result" in restore
                or restore["command"] != "python scripts/dev-task.py recover " + device["task_run"]
                or any(x["write_scope"] != "app-only" for x in (device, restore))):
            raise ValueError("恢复入口与装机任务或范围不一致")
        if (device["resource_image_sha256"] != shape["image_sha256"]
                or device["resource_graph_sha256"] != shape["graph_sha256"]
                or device["app_sha256"] != build["app_sha256"] or device["app_elf_sha256"] != build["app_elf_sha256"]
                or device["pinned_package_report_sha256"] != candidate["sources"]["package_report_sha256"]
                or not re.fullmatch(r"boot-[0-9a-f]{32}", device["boot_id"])
                or device["dispatches"] < 1 or device["readback_bytes"] < build["app_bytes"]
                or any(device[key] is not True for key in ("installed_app_matches_candidate", "candidate_app_matches_build",
                                                            "nvs_preserved", "resource_partition_preserved"))):
            raise ValueError("安装回执与候选 App、资源区或 NVS 状态不一致")
        perf = candidate["performance"]
        counts = perf["counts"]
        if (not counts or set(counts) - set(ORDER)
                or any(type(count) is not int or count < 0 for count in counts.values())
                or perf["checks"] <= 0 or sum(counts.values()) != perf["checks"]
                or next((key for key in ORDER if counts.get(key)), None) != perf["status"]
                or not re.fullmatch(r"[a-f0-9]{64}", perf["policy_sha256"])):
            raise ValueError("性能预算计数或结论不一致")
        if (any(gates[k] != "passed" for k in ("install", "reconnect", "automatic_regression"))
                or any(gates[k] not in ("pending", "passed", "failed") for k in MANUAL)
                or device["replies"] < 0 or device["basic_steps"] != 5 or device["tool_steps"] != 16
                or (gates["performance"] == "passed" and device["replies"] < 3)
                or gates["performance"] != perf["status"]
                or candidate.get("status") != status(gates)):
            raise ValueError("候选状态与安装回执或实机验收记录不一致")
        if comparison is not None and (
                any(comparison["candidate"][k] != device[k] for k in ("boot_id", "app_elf_sha256"))
                or Counter(c["status"] for c in comparison["budget"]["checks"]) != comparison["budget"]["counts"]
                or candidate["performance"] != performance_facts(comparison)):
            raise ValueError("性能与安装记录来自不同版本或不同开机")
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"候选字段不完整 {error}") from error
    return {"valid": True, "candidate_id": candidate["candidate_id"], "status": candidate["status"],
            "manual_pending": [key for key in MANUAL if gates[key] != "passed"]}


def published():
    """Offline guides and CI use only the public, versioned pair, never a private flash dump."""
    record, chart = load_json(OUTPUT), load_json(PERFORMANCE)
    validate(record, chart)
    return record, chart


def build_candidate():
    return export()[0] if TASK.is_file() else published()[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "check"))
    parser.add_argument("--output", type=Path, help="write a separate JSON snapshot")
    parser.add_argument("--task", help="realtime-face build, installation or recovery task")
    args = parser.parse_args()
    try:
        path = runpy.run_path(str(ROOT / "scripts/dev-task.py"))["manifest_path"](args.task) if args.task else TASK
        live = bool(args.task) or path.is_file()
        candidate, chart = export(path) if live else published()
        result = validate(candidate, chart)
        result["source"] = ("local-build" if candidate["status"] == "built" else "local-transaction") if live else "public-snapshot"
        output = args.output or (path.with_name("release-candidate.json") if args.task else OUTPUT)
        result["output"] = str(output)
        outputs = [(output, candidate)]
        if output.resolve() == OUTPUT:
            if chart is None or path != TASK:
                parser.error("本地任务使用 --task 单独归档，保留指南的历史装机与性能记录")
            outputs.append((PERFORMANCE, chart))
        elif output.resolve() in (PERFORMANCE, path.resolve()):
            parser.error("请为候选选择独立的输出文件")
        for file, record in outputs:
            content = (json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            if args.action == "build":
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(content)
            elif not file.is_file() or file.read_bytes() != content:
                parser.exit(1, f"Release candidate is stale. Run python scripts/release_candidate.py build ({file.name})\n")
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
