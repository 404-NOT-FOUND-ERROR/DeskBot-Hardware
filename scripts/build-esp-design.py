#!/usr/bin/env python3
"""Generate the offline ESPDesign guide from the spec and project data."""

from __future__ import annotations

import argparse
import base64
from hashlib import sha256
import json
import tempfile
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from urllib.parse import quote

from build_log import ROOT, diagnose
from build_recipes import BOOT_COMPONENT, BOOT_IMAGE, DAILY_REFERENCE, PROTECTED, load_recipes

sys.path.insert(0, str(ROOT))
from scripts.display_menu_contract import build_contract
from scripts.display_menu_preview import controller_wasm, preview_html
from scripts.dev_features import CATALOG, FEATURE_ID, IDEA_SCHEMA, RESERVED_ID, brief, feature_index
from scripts.dev_impact import ImpactIndex
from scripts.feature_share import TARGET, read_partition_map, share_catalog
from scripts.dev_task_verify import command as verify_command, next_action
from scripts.display_menu_observation import BASE_STEPS, TOOL_STEPS, FOCUS_ROUTES
from scripts.performance_retest import build_plan
from scripts.interaction_trace import guide_examples
from scripts.release_candidate import published, validate as validate_candidate, OUTPUT as RELEASE_OUTPUT, PERFORMANCE
from scripts.motion_preview import motion_export_fingerprint, motion_data


SPEC = ROOT / "ESPDesign.md"
TEMPLATE = ROOT / "scripts/esp-design.html"
OUTPUT = ROOT / "artifacts/esp-design/index.html"
REGISTRY = ROOT / "contracts/dev-modules.v1.json"
WORKFLOW = ROOT / ".github/workflows/host-checks.yml"
PERFORMANCE_EXAMPLE = ROOT / "docs/esp-design/performance-example.json"
PERFORMANCE_REPEAT = ROOT / "docs/esp-design/performance-repeat-20261224.json"
OFFLINE_CANDIDATE = ROOT / "docs/esp-design/release-offline-20261224.json"
BUILD_SAMPLE = {
    "id": "build-fe_rs469",
    "app_bytes": 3_685_920,
    "app_headroom_bytes": 2_458_080,
    "source": "docs/firmware-performance-architecture.md#12-月-18-日表情背景写入实测",
}
RULES = {
    "capabilities": "能力与功能模板",
    "execution": "协作与执行",
    "modules": "定位模块",
    "runtime": "运行时与状态所有者",
    "declarations": "声明、复用与硬件边界",
    "source": "源定义与生成链路",
    "build": "复现与低噪构建",
    "continuous": "自动化检查与设备回执",
    "device": "安装、设备观察与交付",
    "visuals": "可视化规则",
}


def install_sample(release):
    device = release["installation"]
    return dict(task=device["task_run"], build=release["build"]["run"], port=device["port"],
                app_elf_sha256=device["app_elf_sha256"], boot_id=device["boot_id"],
                rollback=release["recovery"]["rollback_edition"],
                manual=dict(screen=release["gates"]["manual_screen"],
                            three_round_voice=release["gates"]["manual_three_round_voice"]),
                source=RELEASE_OUTPUT.relative_to(ROOT).as_posix())


def verification_guide(report: dict) -> dict:
    """Project the public comparison into the same decision as the local task."""
    budget = report["budget"]
    written = next(c for c in budget["checks"] if c["group"] == "voice" and c["metric"] == "written")
    if written["samples"] and not written["candidate"]:
        raise ValueError("The excerpt needs an explicit count of replies with frames")
    sample = dict(tools=report["candidate"]["display_regression"],
                  replies=written["samples"], required=written["required"],
                  budget={key: budget[key] for key in ("counts", "status", "first_issue")})
    sample["next"] = next_action(sample)
    sample["retest"] = build_plan(report)
    return {
        "sample": sample, "basic_steps": len(BASE_STEPS), "tool_steps": len(TOOL_STEPS),
        "commands": {key: verify_command("<run-id>", key) for key in ("verify", "tools", "voice", *FOCUS_ROUTES)},
    }


def read_ci_jobs() -> list[dict]:
    # The guide displays the job titles and named steps from this workflow.
    jobs = []
    active_job = None
    reading_jobs = False
    for line in WORKFLOW.read_text(encoding="utf-8").splitlines():
        if line == "jobs:":
            reading_jobs = True
            continue
        if not reading_jobs:
            continue
        job = re.fullmatch(r"  ([a-z0-9_-]+):", line)
        if job:
            active_job = {"id": job.group(1), "name": job.group(1), "steps": []}
            jobs.append(active_job)
            continue
        if line.startswith("    name: ") and active_job is not None:
            active_job["name"] = line.removeprefix("    name: ")
            continue
        step = re.fullmatch(r"      - name: (.+)", line)
        if step and active_job is not None:
            active_job["steps"].append(step.group(1))
    return jobs


def build_example() -> dict:
    # A small fabricated transcript demonstrates the same diagnostic used by idf-build.py.
    log = [
        "-- Found Git",
        "-- Building ESP-IDF components for target esp32s3",
        "-- Configuring done",
        "-- Generating done",
        "[14/96] Building CXX object main/app_mcp.cc.obj",
        "[42/96] Building CXX object main/audio_service.cc.obj",
        "[51/96] Building CXX object main/boards/esp_vocat/audio_analysis.cc.obj",
        "FAILED: esp-idf/main/CMakeFiles/__idf_main.dir/boards/esp_vocat/audio_analysis.cc.obj",
        "main/boards/esp_vocat/audio_analysis.cc:124:9: error: 'sample_time' was not declared in this scope",
        "  124 |     if (sample_time > deadline) {",
        "      |         ^~~~~~~~~~~",
        "[52/96] Building CXX object main/display/emote_display.cc.obj",
        "[53/96] Building CXX object main/audio_codecs.cc.obj",
        "ninja: build stopped: subcommand failed.",
    ]
    # Shortened from run 52497907246. Keep the historical versions in the
    # example and derive the current build pin from the actual requirements.
    requirements = "tests/requirements-firmware-build.txt"
    pins = re.findall(r"^esptool==(\d+\.\d+\.\d+)$",
                      (ROOT / requirements).read_text(encoding="utf-8"), re.MULTILINE)
    if len(pins) != 1:
        raise ValueError("Expected a single esptool build pin")
    preflight = [
        "=== Windows toolchain ===",
        "Exception: scripts/preflight-deskbot-toolchain.ps1:41",
        "  | Command failed (1): python.exe idf.py --version",
        "  | The following Python requirements are not satisfied:",
        "  | Requirement 'esptool~=4.14' was not met. Installed version: 4.12.0",
        "Preflight error: idf.py --version",
    ]
    # The first clean Windows build reached verification in run 52685295063.
    # Show its failing output alongside the retained reference, not a live run.
    baseline = json.loads(DAILY_REFERENCE.read_bytes())["artifacts"][BOOT_IMAGE]
    verification = [
        "ESP-IDF v5.5.5",
        "Build complete",
        f"Reference: {BOOT_IMAGE} · {baseline['bytes']} B",
        f"Reference SHA-256: {baseline['sha256']}",
        "Verification error: protected build outputs differ from the accepted baseline: " + BOOT_IMAGE,
    ]
    return {
        "log": log, "diagnostic": diagnose(log), "keyword": "audio_analysis",
        "action": "从报错行找到 sample_time，检查它在哪个作用域声明，再重跑编译。",
        "dependency": {
            "log": preflight, "diagnostic": diagnose(preflight), "keyword": "esptool",
            "pin": pins[0], "source": requirements,
            "action": f"这次预检发现 esptool 版本冲突。新构建环境按清单安装 {pins[0]}，再运行 doctor 核对 ESP-IDF 依赖。",
        },
        "verification": {
            "log": verification, "diagnostic": diagnose(verification), "keyword": "bootloader",
            "source": "firmware/releases/esp_vocat_n32r16/" + BOOT_COMPONENT,
            "reference": DAILY_REFERENCE.relative_to(ROOT).as_posix(),
            "action": f"编译结束了，{len(PROTECTED)} 项保护产物里只有启动程序的摘要变了。对照版本字段，再用原版标签重编，逐字节核对 {baseline['bytes']:,} B。",
        },
    }


def task_guide(modules: list[dict]) -> dict:
    module = next(record for record in modules if record["id"] == "device-memo")
    scenario = module["scenarios"]["memo-capacity"]
    return {
        "module": module["id"],
        "name": module["name"],
        "profile": module["build_profile"],
        "scenario": scenario,
        "browser_check": module["browser_check"],
        "plan_command": "python scripts/dev-task.py plan device-memo --scenario memo-capacity",
        "start_command": "python scripts/dev-task.py start device-memo --scenario memo-capacity",
        "show_command": "python scripts/dev-task.py show <run-id>",
        "batch_command": "python scripts/dev-task.py check <run-id> --batch",
    }


def execution_guide(spec: str) -> list[dict]:
    section = spec.replace("\r\n", "\n").split("## 协作与执行\n", 1)[1].split("\n## ", 1)[0]
    examples = {
        "讨论与诊断": ("discussion", "已经记了八条待办，再说一句「周六带充电线」，会挤掉哪一条？"),
        "文档与电脑工具": ("host", "在预览里试两次。先让八条都待办，再勾完一条，看看新记录存在哪里。"),
        "固件候选": ("firmware", "让小智和圆屏读写同一份备忘录，八条都没完成时，提醒我已经满了。"),
        "实机交付": ("device", "装好这一版，听小智读出「周六带充电线」，再滑到备忘录核对。"),
    }
    rows = []
    for line in section.splitlines():
        cells = [part.strip() for part in line.split("|")[1:-1]]
        if len(cells) == 3 and cells[0] != "任务" and not cells[0].startswith("---"):
            rows.append(cells)
    if len(rows) != len(examples) or {row[0] for row in rows} != set(examples):
        raise ValueError("Execution examples must match the task scopes in ESPDesign.md")
    return [
        {"id": examples[name][0], "story": examples[name][1], "name": name, "work": work, "evidence": proof}
        for name, work, proof in rows
    ]


def shared_button_guide(module: dict, contract: dict) -> dict:
    sources = module["sources"]
    buttons = {name: contract["scenes"]["memo"][name] for name in ("cancel", "remove")}
    component = buttons["cancel"]["component"]
    return {
        "buttons": buttons,
        "usage_count": len(contract["components"][component]["uses"]),
        "links": [
            ["布局 JSON", sources["canonical_display_scene"]],
            ["场景编译器", sources["tool_scene_compiler"]],
            ["LVGL 按钮", sources["shared_widget_implementation"]],
            ["浏览器交互检查", module["preview"]["browser_check"]],
        ],
    }


def character_workbench(folder: Path) -> dict:
    """Validate the shipped players against the local tables and production renderer."""
    export = (ROOT / "artifacts/round-face-v2/characters.html").read_text(encoding="utf-8")
    cast = json.loads(export.split("window.cast=", 1)[1].split(";</script>", 1)[0])
    generator = ROOT / "scripts/build-procedural-face.py"
    motion_builder = runpy.run_path(str(generator))
    base = motion_data()
    base["character"] = base["data"]["character"]
    base["themes"] = {}
    for theme in ("cowboy", "vampire"):
        source = ROOT / f"assets/procedural-face/themes/{theme}.json"
        contract = json.loads(source.read_bytes(), object_pairs_hook=motion_builder["unique_object"])
        if contract.get("character") != theme or contract.get("schema") != "deskbot.procedural_motion/v3":
            raise ValueError(f"Invalid {theme} character motion source")
        if contract["semanticOrder"] != base["data"]["semanticOrder"]:
            raise ValueError(f"{theme} character semantics differ from the shared role vocabulary")
        include_dir = folder / f"{theme}-include"
        include_dir.mkdir(parents=True, exist_ok=True)
        header = include_dir / "studio_procedural_motion.h"
        result = subprocess.run([sys.executable, "-B", str(generator), "--input", str(source), "--output", str(header)],
                                cwd=ROOT, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=30)
        if result.returncode:
            raise ValueError(result.stderr or result.stdout or f"{theme} action table generation failed")
        wasm_path = folder / f"{theme}.wasm"
        player = cast[theme]
        wasm_path.write_bytes(base64.b64decode(player["bytes"], validate=True))
        compiler = player["fingerprint_components"]["compiler"]
        if compiler.get("path") not in ("zig", "zig.exe") or not re.fullmatch("[0-9a-f]{64}", compiler.get("sha256", "")):
            raise ValueError(f"Invalid compiler record for {theme}")
        fingerprint = motion_export_fingerprint(theme, source, generator, header, wasm_path, compiler)
        if (fingerprint["components"] != player["fingerprint_components"] or
                fingerprint["sha256"] != player["fingerprint"] or
                fingerprint["components"]["preview_wasm"]["sha256"] != player["sha256"]):
            raise ValueError(f"Stale {theme} preview. Run python scripts/build-theme-previews.py")
        base["themes"][theme] = {
            "source_sha256": sha256(source.read_bytes()).hexdigest(),
            "generator_sha256": sha256(generator.read_bytes()).hexdigest(),
            "compiled_header_sha256": sha256(header.read_bytes()).hexdigest(),
            "wasm_sha256": player["sha256"],
            "fingerprint": fingerprint,
            "fingerprint_sha256": fingerprint["sha256"],
            "wasm": player["bytes"],
        }
        base["themes"][theme]["data"] = contract
        if theme == base["character"] and (
                contract != base["data"] or
                base["themes"][theme]["compiled_header_sha256"] != base["header_sha256"]):
            raise ValueError(f"{theme} preview differs from the active firmware motion table")
    return base


def capability_plan(registry: dict, contract: dict) -> dict:
    plan = json.loads(CATALOG.read_bytes())

    def identifiers(section):
        ids = {item["id"] for item in plan[section]}
        if not ids or len(ids) != len(plan[section]):
            raise ValueError(f"Empty section or duplicate ID in {section}")
        return ids

    groups = identifiers("groups")
    capabilities = identifiers("capabilities")
    identifiers("templates")
    if groups != {item["group"] for item in plan["capabilities"]}:
        raise ValueError("Capability groups must match the menu")
    for item in plan["capabilities"]:
        if not all(item.get(key) for key in ("input", "output", "owner", "status", "next", "sources", "links", "demos")):
            raise ValueError(f"Incomplete capability: {item['id']}")
        for label, result, pose in item["demos"]:
            if not label or not result or pose not in {"smile", "listen", "left", "right", "look", "still"}:
                raise ValueError(f"Invalid example for {item['id']}: {label}")
        sources = registry[item["module"]]["sources"]
        for path in [sources[key] for key in item["sources"]] + [ref for _, ref in item["links"]]:
            if not (ROOT / path.split("#")[0]).is_file():
                raise ValueError(f"Missing capability reference {item['id']}: {path}")
    unused = capabilities.copy()
    for template in plan["templates"]:
        if not all(template.get(key) for key in ("capabilities", "steps", "request", "existing", "next", "check")):
            raise ValueError(f"Incomplete template: {template['id']}")
        unused.difference_update(template["capabilities"])
    if unused:
        raise ValueError("Capabilities without an example: " + ", ".join(sorted(unused)))
    features = feature_index(plan, registry, contract)
    plan["idea"] = {"schema": IDEA_SCHEMA, "pattern": FEATURE_ID.pattern, "reserved": RESERVED_ID.pattern}
    example = json.loads((CATALOG.parent / "sip-counter-check.json").read_bytes())
    plan["creator_example"] = {"base": "knock", "report": example}
    plan["share"] = share_catalog(features)
    plan["features"] = {key: {**item, "brief": brief(item)} for key, item in features.items()}
    with tempfile.TemporaryDirectory(prefix="esp-design-") as folder:
        plan["tools_wasm"] = controller_wasm(Path(folder), "tools")
    plan["preview"] = preview_html(ROOT / contract["source"], start_page="__FEATURE_PAGE__",
                                   embedded=True, tools_wasm=plan["tools_wasm"])
    roadmap = (ROOT / "docs/agent-standardization-roadmap.md").read_text(encoding="utf-8")
    section = roadmap.split("## 接下来的开发顺序\n", 1)[-1].split("\n#", 1)[0]
    plan["roadmap"] = [
        dict(zip(("id", "name", "story", "acceptance"), match.groups()))
        for match in re.finditer(r"^\| (\d{2}) \| ([^|\n]+) \| ([^|\n]+) \| ([^|\n]+) \|$", section, re.M)
    ]
    if [row["id"] for row in plan["roadmap"]] != [f"{n:02}" for n in range(1, 9)]:
        raise ValueError("Expected roadmap stages 01 through 08")
    return plan


def page(output: Path) -> str:
    modules = json.loads(REGISTRY.read_bytes())["modules"]
    target = json.loads(TARGET.read_bytes())
    try:
        base_url = quote(Path(os.path.relpath(ROOT, output.parent)).as_posix()) + "/"
    except ValueError:  # A custom output can be on another Windows drive.
        base_url = ROOT.as_uri() + "/"

    spec_bytes = SPEC.read_bytes()
    spec = spec_bytes.decode("utf-8")
    headings = set(spec.splitlines())
    for rule in RULES.values():
        if f"## {rule}" not in headings:
            raise ValueError(f"Missing linked rule in ESPDesign.md: {rule}")

    board_data = {key: target[key] for key in (
        "id", "chip", "board", "flash_bytes", "psram_bytes", "assets", "minimum_app_headroom_bytes",
    )}
    board_data["partitions"] = read_partition_map()
    registry = {module["id"]: module for module in modules}
    screen = registry["display-menu"]["sources"]
    face = registry["realtime-face"]["sources"]
    expressions = registry["expression-workbench"]["sources"]
    voice = registry["xiaozhi-voice"]["sources"]
    scene_contract = build_contract(ROOT / screen["canonical_display_scene"])
    board_data["screen"] = scene_contract["screen"]
    source_routes = [
        {
            "id": "screen",
            "name": "圆屏页面",
            "summary": "从一颗闹钟刻度开始，对照柔光与点阵两版圆屏。实装界面的坐标、触区和事件可在下方查到，预览和固件共用一份场景 JSON。",
            "definition": screen["canonical_display_scene"],
            "generator": screen["scene_generator"],
            "runtime": screen["gestures_and_pages"],
            "proof": registry["display-menu"]["preview"]["browser_check"],
            "command": "python scripts/dev-module.py display-menu preview --firmware\npython scripts/dev-module.py display-menu check\nnode tests/display-menu-layout-browser.cjs",
        },
        {
            "id": "face",
            "name": "实时表情",
            "summary": "角色动作和扬声器口型汇入同一帧。后台画好双眼、嘴和道具，圆屏按相邻两帧的轮廓更新。",
            "definition": face["motion_poses"],
            "generator": face["motion_generator"],
            "runtime": face["renderer"],
            "proof": face["native_rendering_tests"],
            "command": "python scripts/dev-module.py realtime-face check --browser",
        },
        {
            "id": "board",
            "name": "板型与分区",
            "summary": "目标、分区和锁文件进入预检，构建报告记录实际产物和余量。",
            "definition": "firmware/releases/esp_vocat_n32r16/target.json",
            "generator": "scripts/idf-build.py",
            "runtime": "firmware/releases/esp_vocat_n32r16/partitions.csv",
            "proof": "docs/agent-development.md",
            "command": "python scripts/idf-build.py doctor --recipe daily\npython scripts/idf-build.py build --recipe daily --wifi-profile $deskbotWifiProfile\npython scripts/idf-build.py verify --run <build-id>",
        },
        {
            "id": "assets",
            "name": "替换表情素材",
            "summary": "GIF／EAF／PNG 选定语义和镜像后，打包器生成 DFM1 圆屏资源。电脑预览与固件播放器核对同一份素材。",
            "definition": "docs/expression-pipeline.md",
            "generator": expressions["packager"],
            "runtime": expressions["firmware_player"],
            "proof": registry["expression-workbench"]["browser_check"],
            "command": "python scripts/dev-module.py expression-workbench check --browser",
        },
        {
            "id": "voice",
            "name": "小智接收组件",
            "summary": "构建准备生成 UDP 接收组件，编译数据库指向实际编译的替换源码。语音专项也检查会话清理和回复看门狗。",
            "definition": voice["udp_receiver_derivation"],
            "generator": voice["n32r16_driver_preparation"],
            "runtime": voice["application_session"],
            "proof": "docs/voice-handoff.md",
            "command": "python scripts/dev-module.py xiaozhi-voice check",
        },
    ]
    journeys = [
        {
            "id": "conversation",
            "title": "问它最近在聚形域做了什么",
            "status": "近况查询与语音分享已实测",
            "nodes": [
                ["本体收音", "说话经麦克风进入当前小智会话。"],
                ["小智云", "负责中文听写和当轮回答。"],
                ["客户端存档", "小智按需使用 MCP 查询近况或保存主人明确分享的内容。"],
                ["本体回应", "字幕和情绪交给圆屏，回复音频送到扬声器。"],
            ],
            "agent": "答错近况，先查 MCP 返回的生活记录。听不见回答，沿本体会话、UDP 接收和音频播放回执追查。",
            "module": "xiaozhi-voice",
            "links": [["小智接入", "docs/xiaozhi-cloud-life-bridge.md"], ["会话与回复音频", "docs/voice-handoff.md"]],
        },
        {
            "id": "touch",
            "trace_example": "touch-listening",
            "title": "摸一下有表情，三连触开聊",
            "status": "本地回应与联网摸头已实测",
            "nodes": [
                ["头顶触摸", "本体识别单触和 1.5 秒内的三连触。"],
                ["本体即时回应", "单触播短表情，三连触走小智唤醒入口。"],
                ["Wi-Fi 上传", "联网三连触事件进入发送队列，恢复连接后可以补传。"],
                ["客户端入档", "按设备、开机和手势时间去重，成功保存后返回回执。"],
            ],
            "agent": "屏幕已回应但存档缺一笔，就从联网队列和客户端回执开始查。",
            "module": "daily-interaction",
            "links": [["身体事件合并接口", "docs/body-wifi-combined.md"], ["触摸接入", "docs/body-touch-wifi.md"]],
        },
        {
            "id": "tools",
            "title": "说一句设闹钟，圆屏也能改",
            "status": "单次和每天闹钟已实测",
            "nodes": [
                ["语音或点按", "小智工具和圆屏都能修改同一条记录。"],
                ["本地状态", "对应控制器维护时间、重复方式和下次响铃。"],
                ["圆屏工具", "LVGL 根据共享场景绘制，闹钟与番茄钟复用表盘控件。"],
                ["到时提醒", "本体按对话状态播放提示音，待机可接小智播报。"],
            ],
            "agent": "计时规则查控制器，显示和触区查共享场景。备忘录同样由语音和圆屏共用本地存储。",
            "module": "display-menu",
            "links": [["闹钟语义与操作", "docs/alarm-management.md"], ["备忘录与容量", "docs/device-memo.md"]],
        },
        {
            "id": "gaze",
            "trace_example": "gaze-turn",
            "title": "从侧面说话到桌宠转向",
            "status": "固件链路已登记 · 实体声源时序待测",
            "nodes": [
                ["双麦输入", "本体估计说话方向并更新跟踪目标。"],
                ["眼动与送屏", "渲染器更新双眼，记录对应帧的 LCD 完成时间。"],
                ["本体请求", "眼动达到条件后，通过 UART 发出转向角度。"],
                ["C61 底座", "执行转向并报告状态，现场观察起转时机。"],
            ],
            "agent": "从最后一个完成的回执往下查。若 LCD 完成时间为 0，按保底转向分支判读。",
            "module": "daily-interaction",
            "links": [["生产联动入口", "docs/voice-gaze-turn.md"]],
        },
        {
            "id": "shell",
            "title": "主人确认安装新的外壳",
            "status": "手动确认与角色切换已实测",
            "nodes": [
                ["外壳安装", "底座磁场读数可提供匹配线索。"],
                ["形象工作台", "显示外壳与角色的关联，主人也可手动选择。"],
                ["主人确认", "本体采用对应表情，工作台核对保存结果。"],
                ["客户端同步", "记录已采用的形态，持续身份与共同记忆延续。"],
            ],
            "agent": "查换壳时，从候选、确认到角色保存逐项读回执。若换的是表情包，沿配套 App 与资源的安装事务核对。",
            "links": [["主人确认记录", "docs/shell-installation-confirmation.md"], ["确认服务源码", "protocol/shell_installation.py"], ["表情资源与安装", "docs/expression-pipeline.md"]],
        },
        {
            "id": "life",
            "title": "外界见闻让它慢慢长出新兴趣",
            "status": "整体产品路线 · 客户端研发中",
            "nodes": [
                ["多源输入", "主人的分享和外界见闻进入客户端。"],
                ["聚形域生活", "它在自己的世界里遇见这些事，慢慢长出新喜好。"],
                ["萌生愿望", "它想成为新的样子，把想法说给主人听。"],
                ["做成新外壳", "主人同意后，一起确认形象、制作、打印和安装。"],
            ],
            "agent": "自主生活和愿望演化由客户端推进。硬件侧已经有表达执行、角色资源制作和主人确认的接口。",
            "links": [["产品愿景", "docs/product-vision.md"], ["产品旅程", "docs/product-journey-20261116.md"]],
        },
    ]

    release, current = published()
    offline = json.loads(OFFLINE_CANDIDATE.read_bytes())
    if validate_candidate(offline)["status"] != "built" or offline["build"]["recipe"] != "offline-ci":
        raise ValueError("请为电脑示例选择回环构建记录")
    plan = capability_plan(registry, scene_contract)
    impact = ImpactIndex(registry, plan)
    if missing := impact.missing - impact.products:
        raise ValueError(f"登记输入缺失 {sorted(missing)}")
    data = {
        "spec": spec,
        "ulemii": json.loads((ROOT / "contracts/ulemii-focus.v1.json").read_bytes()),
        "revision": sha256(spec_bytes).hexdigest()[:12],
        "root": base_url,
        "rules": RULES,
        "capability_plan": plan,
        "impact": impact.guide(),
        "execution_guide": execution_guide(spec),
        "modules": modules,
        "board": board_data,
        "source_routes": source_routes,
        "journeys": journeys,
        "task_guide": task_guide(modules),
        "shared_button_guide": shared_button_guide(registry["display-menu"], scene_contract),
        "scene_contract": scene_contract,
        "interaction_trace": guide_examples(),
        "install_sample": install_sample(release),
        "performance_path": PERFORMANCE.relative_to(ROOT).as_posix(),
        "performance_example": json.loads(PERFORMANCE_EXAMPLE.read_bytes()),
        "performance_current": current,
        "performance_repeat_path": PERFORMANCE_REPEAT.relative_to(ROOT).as_posix(),
        "performance_repeat_current": json.loads(PERFORMANCE_REPEAT.read_bytes()),
        "verification": verification_guide(current),
        "build_recipes": list(load_recipes().values()),
        "ci_jobs": read_ci_jobs(),
        "build_sample": BUILD_SAMPLE,
        "build": build_example(),
        "release_candidate": release,
        "release_offline": offline,
        "release_offline_path": OFFLINE_CANDIDATE.relative_to(ROOT).as_posix(),
    }
    with tempfile.TemporaryDirectory(prefix="esp-design-face-") as folder:
        data["motion_workbench"] = character_workbench(Path(folder))
    embedded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    template = TEMPLATE.read_text(encoding="utf-8")
    if template.count("__DESIGN_PAYLOAD__") != 1:
        raise ValueError("Guide template must have one data placeholder")
    for name in ("creator", "share", "face-workbench", "release", "impact", "ulemii"):
        script = TEMPLATE.with_name(f"esp-design-{name}.js").read_text(encoding="utf-8")
        marker = f"__{name.upper()}_SCRIPT__"
        if template.count(marker) != 1 or "</script" in script.lower():
            raise ValueError(f"Expected one inline {name} script")
        template = template.replace(marker, script)
    return template.replace("__DESIGN_PAYLOAD__", embedded)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--check", action="store_true", help="check the generated HTML without writing it")
    args = parser.parse_args()
    output = args.output.resolve()
    try:
        content = page(output).encode("utf-8")
        if args.check:
            if not output.is_file() or output.read_bytes() != content:
                parser.exit(1, "ESPDesign guide is stale. Run python scripts/build-esp-design.py.\n")
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(content)
    except (OSError, KeyError, ValueError) as error:
        parser.exit(1, f"ESPDesign: {error}\n")
    print(output)


if __name__ == "__main__":
    main()
