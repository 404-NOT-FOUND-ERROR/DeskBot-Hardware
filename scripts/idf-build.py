#!/usr/bin/env python3
"""Preflight, build, and inspect the Windows DeskBot body firmware."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile

from build_log import ROOT, WORK, clean_log, diagnose, excerpt, new_run, print_excerpt, write_json

sys.path.insert(0, str(ROOT))
from scripts.build_recipes import (
    BOOT_COMPONENT, BOOT_CONFIG, BOOT_IMAGE, CATALOG, DAILY_REFERENCE, PROTECTED, TABLE,
    firmware_python, load_recipes, resolve_recipe, verify_build_report,
)
from scripts.motion_preview import DRAW_SOURCE_PATHS


SOURCE = ROOT / "firmware/body"
CACHE = WORK / "body-public"
PROFILE = "body-n32r16"
PUBLIC_PROFILE = "body-public-o2f2"
DAILY_CACHE = WORK / PROFILE
DAILY_RELEASE = ROOT / "firmware/releases/esp_vocat_n32r16"
DAILY_PARTITIONS = "partitions/deskbot-upper-assets-8m.csv"
R8 = ROOT / "artifacts/layered-face-20261124-r8"
FACE_MOTION = ROOT / "assets/procedural-face/motion.json"
FACE_GENERATOR = ROOT / "scripts/build-procedural-face.py"
FACE_HEADER = "main/boards/esp_vocat/studio_procedural_motion.h"
FACE_RASTER = "main/boards/esp_vocat/character_raster.inc"
FACE_VOICE_ADAPTER = "main/boards/esp_vocat/studio_voice_mouth.h"
FACE_DRAW_SOURCES = DRAW_SOURCE_PATHS
CHIP = "esp32s3"
IDF_COMMIT = "b774170ff46c393eeb5e495ea37936038d3f4f4f"
DEFAULTS = "sdkconfig.defaults.o2f2"
PARTITIONS = "partitions/v2/16m.csv"
LOCK = "dependencies.lock"
CONFIG_JSON = "config/sdkconfig.json"
EFC_HAPPY_INPUTS = ("deskbot_happy.efc", "esp_efc_codec.h", "esp_efc_codec.c",
                   "efc_codec.h", "efc_simd.h", "libesp_efc_codec.a", "LICENSE")
DAILY_PATCH_INPUTS = ("scripts/prepare-n32r16-display.py", "scripts/e3c3b_display_dma.py",
                      "protocol/udp_receive_stack.py", "protocol/lvgl_psram_heap.py", "scripts/idf-build.py",
                      "scripts/touch_feedback_diagnostic.py", "protocol/gfx_role_timer.py",
                      "protocol/layered_gfx_patch.py", "protocol/frame_timing_patch.py",
                      "protocol/lcd_spi_short_dma.py", "scripts/build-body.ps1",
                      "scripts/build-expression-e1-26-body.py")
CONFIG = {
    "CONFIG_IDF_TARGET": f'"{CHIP}"',
    "CONFIG_BOARD_TYPE_ESP_VOCAT": "y",
    "CONFIG_PARTITION_TABLE_CUSTOM": "y",
    "CONFIG_PARTITION_TABLE_CUSTOM_FILENAME": f'"{PARTITIONS}"',
    "CONFIG_PARTITION_TABLE_FILENAME": f'"{PARTITIONS}"',
    "CONFIG_ESPTOOLPY_FLASHSIZE": '"16MB"',
}
# Use the workflow's PowerShell Core when available so native stderr remains in
# the captured preflight output. Keep Windows PowerShell for older host setups.
POWERSHELL = [shutil.which("pwsh") or "powershell.exe", "-NoProfile", "-File"]


class StepFailed(Exception):
    def __init__(self, returncode: int) -> None:
        self.returncode = returncode


def capture(command: list[str], log, *, env=None, record=True) -> str:
    result = subprocess.run(command, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT)
    if record or result.returncode:
        log.write(result.stdout)
    if result.returncode:
        raise StepFailed(result.returncode)
    return result.stdout.decode("utf-8-sig", errors="replace").strip()


def check_config(path: Path) -> None:
    config = dict(re.findall(r"^(CONFIG_\w+)=(.*)$", path.read_text(encoding="utf-8"), re.M))
    for key, value in CONFIG.items():
        if config.get(key) != value:
            raise ValueError(f"{path.name}: expected {key}={value}, got {config.get(key)!r}")


def preflight(log, profile: str) -> tuple[dict, dict, dict]:
    if os.name != "nt":
        raise ValueError("the DeskBot body toolchain preflight uses Windows PowerShell")
    try:
        import yaml
        from packaging.specifiers import SpecifierSet
    except ImportError as error:
        raise ValueError("run doctor/build with the ESP-IDF Python environment") from error

    log.write(b"=== Windows toolchain ===\n")
    command = [*POWERSHELL, str(ROOT / "scripts/preflight-deskbot-toolchain.ps1"),
               "-Mode", "Build", "-RegistryComponents"]
    result = json.loads(capture(command, log))
    idf = Path(result["idf"]["path"])
    revision = capture(["git", "-C", str(idf), "rev-parse", "HEAD"], log)
    if revision != IDF_COMMIT:
        raise ValueError(f"expected ESP-IDF commit {IDF_COMMIT}, got {revision}")
    lock = yaml.safe_load((SOURCE / LOCK).read_bytes())
    version = lock["dependencies"]["idf"]["version"]
    requirement = yaml.safe_load((SOURCE / "main/idf_component.yml").read_bytes())["dependencies"]["idf"]["version"]
    if lock["target"] != CHIP or version != "5.5.5" or version not in SpecifierSet(requirement):
        raise ValueError(f"target, IDF lock or manifest is incompatible: {lock['target']}, {version}, {requirement}")

    python = Path(result["idf_python"]["path"])
    tools_root = Path(result["tools_path"])
    ulp = tools_root / "tools/esp32ulp-elf/2.38_20240113/esp32ulp-elf/bin"
    rom = tools_root / "tools/esp-rom-elfs/20241011"
    tools = [Path(path).parent for path in result["tool_paths"].values()]
    env = dict(os.environ, IDF_PATH=str(idf), IDF_TARGET=CHIP,
               IDF_TOOLS_PATH=str(tools_root), IDF_PYTHON_ENV_PATH=str(python.parent.parent),
               ESP_IDF_VERSION=version, ESP_ROM_ELF_DIR=str(rom),
               PYTHONUTF8="1", PYTHONIOENCODING="utf-8", IDF_COMPONENT_CHECK_NEW_VERSION="0",
               CMAKE_NINJA_FORCE_RESPONSE_FILE="1", IDF_PY_BUILD_JOBS=os.environ.get("IDF_PY_BUILD_JOBS", "8"))
    env["PATH"] = os.pathsep.join(map(str, [*tools, ulp, python.parent, os.environ.get("PATH", "")]))
    targets = capture([str(python), str(idf / "tools/idf.py"), "--list-targets"], log, env=env)
    if CHIP not in targets.splitlines():
        raise ValueError(f"ESP-IDF does not support {CHIP}")
    report = {"profile": profile, "target": CHIP, "board": "esp_vocat", "idf_revision": revision,
              "idf_requirement": requirement, "config": DEFAULTS, "partitions": PARTITIONS,
              "toolchain": result}
    if profile == PROFILE:
        report.update(n32r16_preflight())
    else:
        check_config(SOURCE / DEFAULTS)
        if not (SOURCE / PARTITIONS).is_file():
            raise ValueError(f"partition CSV is missing: {PARTITIONS}")
    return report, env, lock


def n32r16_preflight() -> dict:
    from protocol.studio_resource_package import load_target

    target = load_target()
    protected = json.loads(DAILY_REFERENCE.read_bytes())["artifacts"]
    if target["chip"] != CHIP or protected[TABLE]["sha256"] != target["partition_table_sha256"]:
        raise ValueError("accepted partition table differs from the N32R16 release target")
    pins = [DAILY_RELEASE / name for name in ("target.json", "partitions.csv", "sdkconfig.defaults", "sdkconfig.daily")]
    pins += [SOURCE / DEFAULTS, SOURCE / LOCK, DAILY_REFERENCE, DAILY_RELEASE / BOOT_COMPONENT]
    inputs = {path.relative_to(ROOT).as_posix(): digest(path) for path in pins}
    return {
        "release_target": target,
        "config": (DAILY_RELEASE / "sdkconfig.daily").relative_to(ROOT).as_posix(),
        "config_sha256": hashlib.sha256(daily_sdkconfig()).hexdigest(),
        "partitions": DAILY_PARTITIONS, "partition_csv_sha256": digest(DAILY_RELEASE / "partitions.csv"),
        "lock_sha256": digest(SOURCE / LOCK), "release_inputs": inputs,
    }


def daily_sdkconfig(sensor_lab: str | None = None) -> bytes:
    from protocol.studio_sensor_lab import effective_overrides
    from protocol.storage_octal import parse_config

    inputs = (SOURCE / DEFAULTS, DAILY_RELEASE / "sdkconfig.defaults", DAILY_RELEASE / "sdkconfig.daily")
    config = {}
    for path in inputs:
        config.update(parse_config(path.read_text(encoding="utf-8")))
    # Assign only one active choice before Kconfig resolves the 32 MiB selections.
    for key in ("CONFIG_ESPTOOLPY_FLASHSIZE_16MB", "CONFIG_ESPTOOLPY_FLASHMODE_QIO",
                "CONFIG_FLASHMODE_QIO", "CONFIG_APP_COMPILE_TIME_DATE", "CONFIG_BOOTLOADER_COMPILE_TIME_DATE"):
        config[key] = "n"
    config["CONFIG_PARTITION_TABLE_FILENAME"] = config["CONFIG_PARTITION_TABLE_CUSTOM_FILENAME"]
    if sensor_lab == "csi":
        # Kconfig migrates the legacy alias to the same option.
        config.pop("CONFIG_ESP32_WIFI_CSI_ENABLED", None)
    for key, value in effective_overrides(sensor_lab).items():
        config[f"CONFIG_{key}"] = ("y" if value else "n") if type(value) is bool else str(value)
    return ("\n".join(f"# {key} is not set" if value == "n" else f"{key}={value}"
                      for key, value in config.items()) + "\n").encode("utf-8")


@contextmanager
def cache_lock(cache: Path):
    import msvcrt

    cache.mkdir(parents=True, exist_ok=True)
    with (cache / "build.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise ValueError(f"another build is using {cache}") from error
        # Closing the file also releases the lock after exceptions or interrupts.
        yield


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage_sources(project: Path, log, *, daily: bool = False,
                  motion_header: bytes | None = None) -> tuple[dict, str]:
    names = capture(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                     "--", "firmware/body"], log, record=False).split("\0")
    files = {name.removeprefix("firmware/body/") for name in names if name and (ROOT / name).is_file()}
    if daily:
        if BOOT_COMPONENT in files:
            raise ValueError("N32R16 bootloader component collides with a body source")
        files.add(BOOT_COMPONENT)
    if motion_header is not None:
        files.add(FACE_HEADER)
    inventory = project.parent / "sources.json"
    previous = set(json.loads(inventory.read_bytes())) if inventory.is_file() else set()
    # Journal the union so a retry can remove files left by an interrupted stage.
    journal = inventory.with_suffix(".tmp")
    journal.write_text(json.dumps(sorted(previous | files)), encoding="utf-8")
    journal.replace(inventory)
    for name in previous - files:
        target = project / name
        if not target.resolve().is_relative_to(project.resolve()):
            raise ValueError(f"invalid staged source: {name}")
        target.unlink(missing_ok=True)

    hashes = {}
    for name in sorted(files):
        source, target = SOURCE / name, project / name
        if daily and name == BOOT_COMPONENT:
            source = DAILY_RELEASE / name
        raw = motion_header if name == FACE_HEADER and motion_header is not None else source.read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        if name == LOCK:
            # The manager resolves this one local component relative to the staged source.
            local = (project / "components/espressif__touch_sensor_fsm").as_posix()
            raw, count = re.subn(rb"(?m)^      path: components/espressif__touch_sensor_fsm(?=\r?$)",
                                 lambda _: f"      path: {local}".encode("utf-8"), raw)
            if count != 1:
                raise ValueError("dependencies.lock: expected one relative local touch path")
        if daily and name == "main/boards/esp_vocat/touch_sensor.cc":
            from scripts.touch_feedback_diagnostic import add_probe
            raw = add_probe(raw, threshold=1)
        if not target.is_file() or target.read_bytes() != raw:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
    journal.write_text(json.dumps(sorted(files)), encoding="utf-8")
    journal.replace(inventory)
    revision = capture(["git", "rev-parse", "HEAD"], log)
    return hashes, revision


def prepare_components(project: Path, lock: dict, donor: Path | None) -> None:
    if donor is None:
        return  # ESP-IDF populates the cache from the locked registry components.
    donor = donor.resolve(strict=True)
    if not donor.is_dir():
        raise ValueError("--component-cache must point at a managed_components directory")
    managed = project / "managed_components"
    for name, dependency in lock["dependencies"].items():
        expected = dependency.get("component_hash")
        if expected is None:
            continue
        relative = name.replace("/", "__")
        component = managed / relative
        if not component.exists():
            managed.mkdir(exist_ok=True)
            # A partial copy never appears at the component manager's cache path.
            with tempfile.TemporaryDirectory(dir=managed) as scratch:
                pending = Path(scratch) / relative
                shutil.copytree(donor / relative, pending)
                pending.rename(component)
        elif (component / ".component_hash").read_text().strip() != expected:
            raise ValueError(f"cached dependency {name} differs from the lock at {component}")


def build_action(action: str, project: Path, output: Path, env: dict, report: dict, log) -> None:
    log.write(f"\n=== ESP-IDF {action.lower()} ===\n".encode("ascii"))
    log.flush()
    command = [
        *POWERSHELL, str(ROOT / "scripts/build-body.ps1"),
        "-ProjectRoot", str(project), "-BuildDirectory", str(output),
        "-IdfPath", env["IDF_PATH"], "-IdfPython", report["toolchain"]["idf_python"]["path"],
        "-Action", action,
    ]
    if report.get("profile") == PROFILE:
        command += ["-N32R16PatchScript", str(ROOT / "scripts/prepare-n32r16-display.py")]
        if report["display_lab"]:
            command.append("-DisplayLab")
        if report.get("sample_pages"):
            command.append("-SamplePages")
        if report.get("memo_first_open"):
            command.append("-MemoFirstOpen")
        if report.get("procedural_face"):
            command.append("-ProceduralFace")
        if report.get("frame_deadline"):
            command.append("-FrameDeadline")
        if report.get("efc_happy_directory"):
            command += ["-EfcHappyDirectory", report["efc_happy_directory"]]
        if report.get("sensor_lab"):
            command += ["-SensorLab", report["sensor_lab"]]
    result = subprocess.run(command, env=env, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        raise StepFailed(result.returncode)


def generate_procedural_face_motion(run: Path, log) -> tuple[bytes, dict]:
    summary_path = run / "procedural-face-generation.json"
    header = run / Path(FACE_HEADER).name
    log.write(b"\n=== Generate procedural face motion ===\n")
    capture([sys.executable, str(FACE_GENERATOR), "--output", str(header),
             "--summary-json", str(summary_path)], log)
    summary = json.loads(summary_path.read_bytes())
    output = header.read_bytes()
    if summary.get("character") in ("cowboy", "vampire"):
        if summary.get("character_id") != f"deskbot.{summary['character']}":
            raise ValueError("real-time face role identity differs from its theme")
        summary["renderer"] = {"path": FACE_RASTER, "sha256": digest(SOURCE / FACE_RASTER)}
        summary["speech_adapter"] = {"path": FACE_VOICE_ADAPTER, "sha256": digest(SOURCE / FACE_VOICE_ADAPTER)}
        summary["draw_source"] = {
            key: {"path": path, "sha256": digest(SOURCE / path)}
            for key, path in FACE_DRAW_SOURCES.items()
        }
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8", newline="\n")
    if (summary.get("schema") != "deskbot.procedural_face_generation/v1"
            or summary.get("input", {}).get("sha256") != digest(FACE_MOTION)
            or summary.get("generator", {}).get("sha256") != digest(FACE_GENERATOR)
            or summary.get("output", {}).get("sha256") != hashlib.sha256(output).hexdigest()):
        raise ValueError("generated real-time face table does not match its recorded inputs")
    summary["summary_path"] = summary_path.relative_to(ROOT).as_posix()
    return output, summary


def verify_outputs(output: Path, project: Path, env: dict, *, daily: bool = False) -> list[Path]:
    if not daily:
        check_config(output / "sdkconfig")
    desc = json.loads((output / "project_description.json").read_bytes())
    flash = json.loads((output / "flasher_args.json").read_bytes())
    if (desc["target"] != CHIP or Path(desc["project_path"]).resolve() != project.resolve()
            or Path(desc["build_dir"]).resolve() != output.resolve()
            or Path(desc["config_file"]).resolve() != (output / "sdkconfig").resolve()
            or Path(desc["config_defaults"]).resolve() != (project / DEFAULTS).resolve()
            or Path(desc["idf_path"]).resolve() != Path(env["IDF_PATH"]).resolve()
            or flash["flash_settings"]["flash_size"] != ("32MB" if daily else "16MB")
            or flash["app"]["file"] != desc["app_bin"]):
        raise ValueError("ESP-IDF metadata does not match the current build")
    artifacts = []
    for name in [desc["app_bin"], desc["app_elf"], flash["partition-table"]["file"]]:
        artifact = (output / name).resolve()
        if not artifact.is_relative_to(output.resolve()) or artifact.stat().st_size == 0:
            raise ValueError(f"invalid build artifact: {artifact}")
        artifacts.append(artifact)
    return artifacts


def archive_outputs(output: Path, artifacts: list[Path], run: Path) -> dict:
    records = {}
    for artifact in artifacts:
        relative = artifact.relative_to(output.resolve())
        snapshot = run / "artifacts" / relative
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(artifact, snapshot)
        records[relative.as_posix()] = {
            "path": str(snapshot), "archive_path": snapshot.relative_to(run).as_posix(),
            "bytes": snapshot.stat().st_size, "sha256": digest(snapshot),
        }
    return records


def build(report: dict, env: dict, lock: dict, log, run: Path) -> None:
    import yaml

    daily = report["profile"] == PROFILE
    cache = DAILY_CACHE if daily else CACHE
    with cache_lock(cache):
        project, output = (cache / "p", cache / "b") if daily else (cache / "project", cache / "build")
        if report["stage"] != "prepare":
            progress(report, run, "prepare")
        motion_header = None
        if daily and report.get("procedural_face"):
            motion_header, report["procedural_face_generation"] = generate_procedural_face_motion(run, log)
        hashes, report["source_revision"] = stage_sources(project, log, daily=daily, motion_header=motion_header)
        build_inputs = dict(hashes)
        if motion_header is not None:
            generation = report["procedural_face_generation"]
            build_inputs.update({item["path"]: item["sha256"]
                                 for item in (generation["input"], generation["generator"])})
            build_inputs.update({item["path"]: item["sha256"]
                                 for item in (generation.get("renderer"), generation.get("speech_adapter"))
                                 if item})
            build_inputs.update({item["path"]: item["sha256"]
                                 for item in generation.get("draw_source", {}).values()})
        shared = runpy.run_path(str(ROOT / "scripts/build-expression-e1-26-body.py"))
        sdkconfig = daily_sdkconfig(report.get("sensor_lab")) if daily else (project / DEFAULTS).read_bytes()
        if daily:
            write_input(project / DAILY_PARTITIONS, (DAILY_RELEASE / "partitions.csv").read_bytes())
        report["config_sha256"] = hashlib.sha256(sdkconfig).hexdigest()
        report["partition_csv_sha256"] = digest(project / (DAILY_PARTITIONS if daily else PARTITIONS))
        report["lock_sha256"] = hashes[LOCK]
        donor = report.get("component_cache")
        prepare_components(project, lock, Path(donor) if donor else None)

        # CMake source globs depend on the file list. Content edits go straight to Ninja.
        config_names = {"CMakeLists.txt", "idf_component.yml", "Kconfig", "Kconfig.projbuild", LOCK}
        inputs = {name: content for name, content in build_inputs.items()
                  if Path(name).name in config_names or name.startswith("sdkconfig.defaults")
                  or name.endswith(".cmake") or name == PARTITIONS
                  or name in (FACE_MOTION.relative_to(ROOT).as_posix(),
                              FACE_GENERATOR.relative_to(ROOT).as_posix())}
        if daily:
            report["patch_inputs"] = {name: digest(ROOT / name) for name in DAILY_PATCH_INPUTS}
            inputs.update(report["patch_inputs"])
            inputs.update(report["release_inputs"])
            inputs.update({name: sha for name, sha in hashes.items()
                           if Path(name).name in {"studio_frame_timing.h", "studio_frame_timing.inc",
                                                  "studio_layered_gfx.h", "listen_overlay_rgb565.h",
                                                  "studio_emote_pipeline.inc", "touch_sensor.cc"}})
            stage_daily_credentials(project, run / "wifi")
        configure_inputs = {"idf_revision": report["idf_revision"], "idf_path": env["IDF_PATH"],
                            "sdkconfig_sha256": report["config_sha256"],
                            "inputs": inputs, "files": sorted(hashes),
                            "display_lab": report.get("display_lab", False), "procedural_face": report.get("procedural_face", False),
                            "frame_deadline": report.get("frame_deadline", False),
                            "memo_first_open": report.get("memo_first_open", False),
                            "sample_pages": report.get("sample_pages", False),
                            "sensor_lab": report.get("sensor_lab")}
        if report.get("efc_happy_directory"):
            configure_inputs["efc_happy_directory"] = report["efc_happy_directory"]
            configure_inputs["efc_happy_sha256"] = report["efc_happy_sha256"]
        key = json.dumps(configure_inputs, sort_keys=True)
        stamp = output / "configure-inputs.json"
        configure = (not (output / "build.ninja").is_file() or not stamp.is_file()
                     or stamp.read_text(encoding="utf-8") != key)
        report["configure"] = configure
        if configure:
            stamp.unlink(missing_ok=True)
            output.mkdir(parents=True, exist_ok=True)
            (output / "sdkconfig").write_bytes(sdkconfig)
            progress(report, run, "configure")
            build_action("Configure", project, output, env, report, log)
            shared["quote_image_effects_link_path"](output, project)

        def verify_lock():
            if shared["normalized_lock"](yaml.safe_load((project / LOCK).read_bytes())) != shared["normalized_lock"](lock):
                raise ValueError("the staged dependency lock differs from the source lock")

        verify_lock()
        # The patch generator verifies exact registry inputs on configuration.
        # Incremental builds verify them again before Ninja reuses its objects.
        if not daily or not configure:
            shared["validate_components"](project, lock)
        if daily:
            verify_daily_configuration(output, report, include_boot=False)
        else:
            check_config(output / "sdkconfig")
        stamp.write_text(key, encoding="utf-8")
        progress(report, run, "build")
        build_action("Build", project, output, env, report, log)
        progress(report, run, "verification")
        verify_lock()
        artifacts = verify_outputs(output, project, env, daily=daily)
        if daily:
            verify_daily_artifacts(output, env, report, build_inputs, run, artifacts)
        else:
            report["artifacts"] = archive_outputs(output, artifacts, run)
        report["source_sha256"] = hashlib.sha256(json.dumps(build_inputs).encode("utf-8")).hexdigest()


def write_input(path: Path, raw: bytes) -> None:
    if not path.is_file() or path.read_bytes() != raw:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)


def stage_wifi_profile(source: Path, profile: Path, resource: dict) -> None:
    source = source.resolve(strict=True)
    if not source.is_relative_to((ROOT / "tmp").resolve()):
        raise ValueError("--wifi-profile must be a paired profile under the repository tmp directory")
    for channel, header in (("expression", "wifi_expression.local.h"), ("touch", "head_touch_wifi.local.h")):
        original = source / channel
        output = profile / channel
        output.mkdir(parents=True)
        receiver = json.loads((original / "receiver.json").read_bytes())
        # Use the existing binding in an isolated copy. The builder pins this
        # copy to the candidate's ELF and resource graph.
        for key in ("token_file", "cert_file"):
            name = receiver[key]
            if (not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.[a-zA-Z0-9]+", name)
                    or name in {"receiver.json", header}):
                raise ValueError(f"expected a local {key} in the {channel} profile")
            shutil.copyfile(original / name, output / name)
        shutil.copyfile(original / header, output / header)
        receiver["firmware_sha256"] = None
        if channel == "expression":
            if receiver["role_id"] not in resource["role_ids"]:
                raise ValueError("Wi-Fi profile role is missing from the r8 resource catalog")
            receiver["graph_sha256"] = resource["graph_sha256"]
        write_json(output / "receiver.json", receiver)


def stage_daily_credentials(project: Path, profile: Path) -> None:
    from protocol import body_credentials

    expression = json.loads((profile / "expression/receiver.json").read_bytes())
    touch = json.loads((profile / "touch/receiver.json").read_bytes())
    if (expression["schema"] != "deskbot.expression-wifi-config.v1"
            or touch["schema"] != "deskbot.head-touch-wifi-config.v1"
            or any(expression[name] != touch[name] for name in ("host", "device_id", "lab"))
            or type(expression["lab"]) is not bool or not re.fullmatch(r"device-[a-f0-9]{32}", touch["device_id"])
            or expression["port"] == touch["port"]):
        raise ValueError("expression and touch profiles must share a device and host and use separate ports")
    host = str(ipaddress.IPv4Address(touch["host"]))
    board = project / "main/boards/esp_vocat"
    credentials = []
    headers = {}
    for name, settings, prefix, suffix in (
        ("touch", touch, "Touch", "head-touch"),
        ("expression", expression, "Expression", "expression/exchange"),
    ):
        port = settings["port"]
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError(f"invalid {name} receiver port")
        folder = profile / name
        header = "head_touch_wifi.local.h" if name == "touch" else "wifi_expression.local.h"
        raw = (folder / header).read_bytes()
        token = (folder / settings["token_file"]).read_text(encoding="ascii").strip()
        cert = (folder / settings["cert_file"]).read_text(encoding="ascii").strip()
        content = raw.decode("ascii").replace("\r\n", "\n")
        if any(value not in content for value in (
            f'k{prefix}Url[] = "https://{host}:{port}/api/hardware/{suffix}";',
            f'k{prefix}Authorization[] = "Bearer {token}";',
            f'R"CERT({cert}\n)CERT"',
        )):
            raise ValueError(f"{name} header does not match its local receiver profile")
        credentials.append((token, cert))
        headers[header] = raw
    (touch_token, touch_cert), (expr_token, expr_cert) = credentials
    pair = body_credentials.encode_bundle(touch_token, expr_token, touch_cert, expr_cert)
    headers["body_network_defaults.local.h"] = (
        "#pragma once\n#include <cstdint>\n"
        f'inline constexpr char kBodyNetworkHost[]="{host}";\n'
        f'inline constexpr uint16_t kBodyTouchPort={touch["port"]};\n'
        f'inline constexpr uint16_t kBodyExpressionPort={expression["port"]};\n'
        f'inline constexpr char kBodyBuiltinCredentials[]="{body_credentials.bundle_id(pair)}";\n'
    ).encode("ascii")
    for name, raw in headers.items():
        write_input(board / name, raw)


def prepare_daily_profile(source: Path, run: Path, target: dict) -> dict:
    from firmware.body.scripts import display_menu_layout as layout

    assets = R8 / "assets-8m.bin"
    roles = R8 / "deskbot-roles.json"
    resource = json.loads((R8 / "report.json").read_bytes())
    scene = layout.LAYOUT.read_bytes()
    scene_config = layout.parse_layout(scene)
    if ROOT / scene_config["home_overlays"]["resource_image"] != assets:
        raise ValueError("home overlay index points outside the N32R16 release resource image")
    if (assets.stat().st_size != target["assets"]["bytes"] or digest(assets) != resource["image_sha256"]
            or digest(roles) != resource["graph_sha256"]):
        raise ValueError("r8 resource image or role catalog differs from its manifest")
    stage_wifi_profile(source, run / "wifi", resource)
    return {"layout": {"scene_sha256": hashlib.sha256(scene).hexdigest(), "header_sha256":
                       hashlib.sha256(layout.header_text(scene_config).encode("ascii")).hexdigest()},
            "resources": {"path": assets.relative_to(ROOT).as_posix(), "image_sha256": resource["image_sha256"],
                          "graph_sha256": resource["graph_sha256"], "bytes": assets.stat().st_size}}


def verify_daily_configuration(output: Path, report: dict, *, include_boot: bool) -> dict:
    from protocol.storage_octal import effective_octal_config

    accepted = json.loads(DAILY_REFERENCE.read_bytes())["artifacts"]
    expected = (CONFIG_JSON, BOOT_CONFIG) if include_boot else (CONFIG_JSON,)
    records = {}
    for name in expected:
        path = output / name
        raw = path.read_bytes()
        config = json.loads(raw)
        effective_octal_config(config, 32)
        records[name] = hashlib.sha256(raw).hexdigest()
        comparable = raw
        if name == CONFIG_JSON and report.get("sensor_lab") == "csi":
            # Allow exactly the app-side CSI option. Preserve the baseline
            # hashes for bootloader config and every other generated setting.
            comparable, edits = re.subn(rb'("ESP_WIFI_CSI_ENABLED"[ \t]*:[ \t]*)true\b', rb'\g<1>false', raw)
            if edits != 1 or config.get("ESP_WIFI_CSI_ENABLED") is not True:
                raise ValueError("CSI is missing from the effective app configuration")
        if hashlib.sha256(comparable).hexdigest() != accepted[name]["sha256"]:
            raise ValueError(f"effective configuration differs from the accepted N32R16 baseline: {name}")
    report["effective_config"] = records
    return accepted


def verify_protected_outputs(output: Path, accepted: dict, report: dict) -> None:
    # Retain the observed hashes even when a comparison fails before archival.
    observed = {name: digest(output / name) for name in PROTECTED}
    report["protected_sha256"] = observed
    protected = {name: value == accepted[name]["sha256"] for name, value in observed.items()}
    report["protected_equal"] = protected
    # esp_bootloader_desc_t starts after the 24-byte image and 8-byte segment
    # headers. Its IDF label is separate from the SDK's actual Git revision.
    with (output / BOOT_IMAGE).open("rb") as stream:
        stream.seek(40)
        report["bootloader_idf_label"] = stream.read(32).partition(b"\0")[0].decode("ascii", "replace")
    different = [name for name, equal in protected.items() if not equal]
    if different:
        raise ValueError(f"protected build outputs differ from the accepted baseline: {', '.join(different)}")


def verify_daily_artifacts(output: Path, env: dict, report: dict, hashes: dict,
                           run: Path, artifacts: list[Path]) -> None:
    from firmware.body.scripts import display_menu_layout as layout
    from protocol.storage_capacity import image_facts
    from protocol.studio_app_deployment import PARTITION, START
    from protocol.studio_sensor_lab import effective_overrides

    accepted = verify_daily_configuration(output, report, include_boot=True)
    verify_protected_outputs(output, accepted, report)
    protected = report["protected_equal"]
    flash = json.loads((output / "flasher_args.json").read_bytes())
    app, elf, table = artifacts
    elf_sha = digest(elf)
    image = app.read_bytes()
    facts = image_facts(image)
    embedded = facts["segments"][0]["file_offset"] + 144
    headroom = PARTITION - len(image)
    minimum_headroom = report["release_target"]["minimum_app_headroom_bytes"]
    if headroom < minimum_headroom:
        raise ValueError(f"App partition headroom is {headroom:,} bytes and requires {minimum_headroom:,}")
    if (facts["configured_flash_bytes"] != report["release_target"]["flash_bytes"]
            or int(flash["app"]["offset"], 0) != START
            or image[embedded:embedded + 32].hex() != elf_sha):
        raise ValueError("App image or ELF does not match the N32R16 release target")
    header = output / "esp-idf/main" / layout.HEADER
    if (digest(header) != report["layout"]["header_sha256"]
            or digest(layout.LAYOUT) != report["layout"]["scene_sha256"]):
        raise ValueError("the built display layout differs from the checked scene")
    compiled = [Path(row["file"]).resolve() for row in json.loads((output / "compile_commands.json").read_bytes())]
    report["compiled_replacements"] = {}
    replacement_sources = []
    for name in ("esp_udp.cc", "lv_mem_core_clib.c", "lvgl_bridge_v9.c", "esp_lcd_panel_io_spi.c"):
        replacement = (output / "deskbot-display" / name).resolve()
        if [path for path in compiled if path.name == name] != [replacement]:
            raise ValueError(f"expected only the generated {name} in the compile database")
        report["compiled_replacements"][name] = {
            "path": f"deskbot-display/{name}", "sha256": digest(replacement),
        }
        replacement_sources.append(replacement)
    from protocol import lcd_spi_short_dma

    lcd_driver = output / "deskbot-display/esp_lcd_panel_io_spi.c"
    expected_driver = lcd_spi_short_dma.driver(
        (Path(env["IDF_PATH"]) / lcd_spi_short_dma.SDK_SOURCE).read_bytes(),
        reserve_color_dma=report.get("sensor_lab") == "csi")
    if lcd_driver.read_bytes() != expected_driver:
        raise ValueError("compiled LCD DMA policy differs from the selected experiment")
    report["lcd_color_dma"] = {"reserved_at_startup": report.get("sensor_lab") == "csi",
                               "bytes_per_slot": 2048 if report.get("sensor_lab") == "csi" else None,
                               "queue_depth": 2}
    nm = report["toolchain"]["build_tools"]["nm"]["path"]
    symbols = subprocess.check_output([nm, "-C", str(elf)], env=env).decode("utf-8", errors="replace")
    required = ("deskbot_body_wifi::(anonymous namespace)::Run", "deskbot_body_credentials::Handle",
                "deskbot_body_network::Handle", "deskbot_head_touch_wifi::Observe", "deskbot_head_touch_wifi::Poll",
                "deskbot_wifi_expression::Observe", "deskbot_wifi_expression::UsbLease", "Application::WakeWordInvoke",
                "deskbot_role::Replay", "gfx_anim_set_surface", "deskbot_flush_worker", "deskbot_frame_timing_tile",
                "alarm_cancel", "alarm_sleep_24h_list", "alarm_get_pomodoro_state", "touch_probe_task",
                "deskbot_memo::RegisterTools", "deskbot_memo::CreatePage", "deskbot_memo::Remove",
                "lv_malloc_core", "heap_caps_malloc_prefer", "heap_caps_realloc_prefer")
    missing = [name for name in required if name not in symbols]
    if ("deskbot_sip::CreatePage(" in symbols) != bool(report.get("sample_pages")):
        raise ValueError("compiled sample pages differ from the selected recipe")
    has_display_lab = "deskbot_display_lab::" in symbols
    sensor_lab = report.get("sensor_lab")
    if ("deskbot_sensor_lab::Start(" in symbols) != bool(sensor_lab):
        raise ValueError("sensor experiment differs from the selected build mode")
    if sensor_lab:
        drivers = {"imu": ("bmi270_sensor_create",), "csi": ("esp_wifi_set_csi",),
                   "peer": ("esp_now_init", "esp_now_register_recv_cb", "esp_now_send")}
        if any(not any(line.endswith(" " + driver) for line in symbols.splitlines())
               for driver in drivers[sensor_lab]):
            raise ValueError("sensor experiment driver was not linked")
    has_display_tools = "alarm_pomodoro_start_diagnostic_minute" in symbols
    has_presentation_timing = all(name in symbols for name in
                                  ("deskbot_display_lab_lvgl_done", "deskbot_display_lab_gfx_done"))
    if ("esp_efc_dec_frame" in symbols) != bool(report.get("efc_happy_directory")):
        raise ValueError("unexpected EFC decoder in the linked DeskBot app")
    if (missing or has_display_lab != report["display_lab"] or has_display_tools != has_display_lab
            or has_presentation_timing != has_display_lab
            or any(f"deskbot_{name}::(anonymous namespace)::Run(" in symbols
                   for name in ("head_touch_wifi", "wifi_expression"))):
        raise ValueError(f"unexpected N32R16 linked features; missing={missing}, display_lab={has_display_lab}")

    if report.get("frame_deadline"):
        generated_core = output / "deskbot-display/gfx_core.c"
        generated_source = generated_core.read_text(encoding="utf-8")
        if "retried_overdue" not in generated_source or "remaining_us" not in generated_source:
            raise ValueError("frame deadline patch is missing from generated GFX core")
        core_sources = [path for path in compiled if path.name == "gfx_core.c"]
        if core_sources != [generated_core.resolve()]:
            raise ValueError("frame deadline GFX core differs from the compiled source")

    if ("deskbot_face::ProceduralFace::Draw(" in symbols) != bool(report.get("procedural_face")):
        raise ValueError("procedural renderer differs from the selected build mode")

    profiles = run / "wifi"
    work = profiles / "expression/build"
    work.mkdir()
    records = archive_outputs(output, [table, *replacement_sources], run)
    for path, sha in ((app, facts["sha256"]), (elf, elf_sha)):
        candidate = work / path.name
        shutil.copy2(path, candidate)
        records[path.name] = {"path": str(candidate), "archive_path": candidate.relative_to(run).as_posix(),
                              "bytes": candidate.stat().st_size, "sha256": sha}
    for channel in ("expression", "touch"):
        path = profiles / channel / "receiver.json"
        profile = json.loads(path.read_bytes())
        profile["firmware_sha256"] = elf_sha
        write_json(path, profile)
    # This receipt is compatible with the existing App-only installer. Source
    # records omit the generated headers that carry the local Wi-Fi pair.
    evidence = {
        "sample_pages": report.get("sample_pages", False),
        "edition": "E3f-9d.7-network-settings", "lab": profile["lab"], "app_elf_sha256": elf_sha,
        "app": {"bytes": len(image), "sha256": facts["sha256"]}, "protected_equal": protected,
        "effective_config_equal": True, "flash": "32MB", "psram_mode": "octal", "worker_stack_bytes": 6144,
        "network_workers": 1, "features": ["wifi_expression", "wifi_head_touch"], "network_settings": True,
        "credential_renewal": True, "nvs_namespace": "deskbot_net", "role_assets": "airboat-face-layered-v1",
        "layered_face": True, "alarm_management": True, "display_lab": report["display_lab"], "frame_timing": True,
        "display_tools": has_display_tools, "display_presentation_timing": has_presentation_timing,
        "memo_first_open": report.get("memo_first_open", False),
        "emote_strip_rows": 60, "emote_pipeline": True,
        "frame_deadline": report.get("frame_deadline", False), "lcd_short_dma": True,
        "lcd_color_dma": report["lcd_color_dma"],
        "face_raster": True, "procedural_face": report.get("procedural_face", False), "display_menu_scene_sha256": report["layout"]["scene_sha256"],
        "display_menu_layout_sha256": report["layout"]["header_sha256"], "resources": report["resources"],
        "baseline_build_report_sha256": digest(DAILY_REFERENCE), "device_written": False,
        "physical_expression_verified": False, "source_sha256": hashes,
    }
    if sensor_lab:
        evidence["sensor_lab"] = sensor_lab
    if overrides := effective_overrides(sensor_lab):
        evidence["effective_config_overrides"] = overrides
    if report.get("efc_happy_directory"):
        evidence["efc_happy_sha256"] = report["efc_happy_sha256"]
    if "procedural_face_generation" in report:
        evidence["procedural_face_generation"] = report["procedural_face_generation"]
    for key in ("recipe", "recipe_catalog_sha256", "task_run_id"):
        if key in report:
            evidence[key] = report[key]
    receipt = work / "report.json"
    write_json(receipt, evidence)
    records["report.json"] = {"path": str(receipt), "archive_path": receipt.relative_to(run).as_posix(),
                              "bytes": receipt.stat().st_size, "sha256": digest(receipt)}
    report.update(app_elf_sha256=elf_sha, app_headroom_bytes=headroom, artifacts=records,
                  display_presentation_timing=has_presentation_timing)


def progress(report: dict, run: Path, stage: str) -> None:
    report["stage"] = stage
    report.setdefault("progress", []).append({"stage": stage, "started_at": datetime.now(timezone.utc).isoformat()})
    write_json(run / "report.json", report)
    print(f"{report['run']} · {stage}", flush=True)


def loopback_profile(run: Path) -> Path:
    resource = json.loads((R8 / "report.json").read_bytes())
    binding = run / "loopback-binding.json"
    write_json(binding, {
        "schema": "deskbot.expression-wifi-config.v1",
        "host": "127.0.0.1",
        "device_id": "device-" + "0" * 32,
        "character_id": "lab",
        "graph_sha256": resource["graph_sha256"],
        "role_id": resource["role_ids"][0],
        "role_revision": None,
        "lab": True,
    })
    paired = runpy.run_path(str(ROOT / "scripts/prepare-body-wifi.py"))
    path = run / "loopback-pair"
    paired["prepare"](path, binding, network_settings=True)
    return path


def execute(action: str, profile: str, *, wifi_profile: Path | None = None, display_lab: bool = False,
            memo_first_open: bool = False, procedural_face: bool = False, frame_deadline: bool = False,
            component_cache: Path | None = None, efc_happy_directory: Path | None = None,
            sensor_lab: str | None = None, recipe: dict | None = None,
            run_directory: Path | None = None, task_run_id: str | None = None) -> int:
    run = run_directory if run_directory is not None else new_run("build-runs", action)
    raw, clean = run / "raw.log", run / "clean.log"
    report = {"schema": "deskbot.idf_build/v1", "run": run.name, "action": action,
              "profile": profile, "stage": "preflight", "raw_log": str(raw), "clean_log": str(clean),
              "frame_deadline": frame_deadline, "state": "running"}
    if recipe is not None:
        if profile != recipe["profile"]:
            raise ValueError("build profile differs from the recipe")
        report.update(recipe=recipe, recipe_catalog_sha256=digest(CATALOG))
        report.update(recipe["features"])
        procedural_face = recipe["features"]["procedural_face"]
        frame_deadline = recipe["features"]["frame_deadline"]
        display_lab = recipe["features"]["display_lab"]
        memo_first_open = recipe["features"]["memo_first_open"]
    if task_run_id is not None:
        report["task_run_id"] = task_run_id
    exit_code = 0
    with raw.open("xb", buffering=0) as log:
        progress(report, run, "preflight")
        try:
            if recipe is not None and (sensor_lab or efc_happy_directory):
                raise ValueError("use the explicit profile entry for sensor and EFC experiments")
            if recipe is not None and recipe["pairing"] == "loopback" and wifi_profile is not None:
                raise ValueError("the loopback recipe generates its own pairing")
            info, env, lock = preflight(log, profile)
            report.update(info)
            if action == "build":
                if component_cache is not None:
                    report["component_cache"] = str(component_cache.resolve(strict=True))
                if efc_happy_directory is not None:
                    folder = efc_happy_directory.resolve(strict=True)
                    report["efc_happy_directory"] = str(folder)
                    report["efc_happy_sha256"] = {name: digest(folder / name) for name in EFC_HAPPY_INPUTS}
                if profile == PROFILE:
                    progress(report, run, "prepare")
                    report["display_lab"] = display_lab
                    if sensor_lab:
                        report["sensor_lab"] = sensor_lab
                    report["memo_first_open"] = memo_first_open
                    report["procedural_face"] = procedural_face
                    report["frame_deadline"] = frame_deadline
                    if recipe is not None and recipe["pairing"] == "loopback":
                        with tempfile.TemporaryDirectory(prefix="loopback-", dir=run) as scratch:
                            lab_profile = loopback_profile(Path(scratch))
                            report.update(prepare_daily_profile(lab_profile, run, report["release_target"]))
                    else:
                        if wifi_profile is None:
                            raise ValueError("N32R16 build requires --wifi-profile")
                        report.update(prepare_daily_profile(wifi_profile, run, report["release_target"]))
                        if recipe is not None:
                            staged = json.loads((run / "wifi/expression/receiver.json").read_bytes())
                            if staged["lab"] is not False:
                                raise ValueError("the local recipe requires a device pairing with lab=false")
                build(report, env, lock, log, run)
        except StepFailed as error:
            exit_code = error.returncode
        except (OSError, KeyError, ValueError) as error:
            log.write(f"\n{report['stage'].capitalize()} error: {error}\n".encode("utf-8"))
            exit_code = 1
        except KeyboardInterrupt:
            log.write(b"\nInterrupted.\n")
            exit_code = 130
    contents = clean_log(raw)
    clean.write_text(contents, encoding="utf-8", newline="\n")
    diagnostic = diagnose(contents.splitlines()) if exit_code else None
    warning_count = sum("warning:" in line.lower() for line in contents.splitlines())
    report.update(exit_code=exit_code, warning_count=warning_count, diagnostic=diagnostic,
                  state="failed" if exit_code else "passed", finished_at=datetime.now(timezone.utc).isoformat())
    write_json(run / "report.json", report)
    print(f"{profile} {action} {'failed' if exit_code else 'passed'} · {report['stage']}"
          f" · {warning_count} warnings")
    if not exit_code and action == "build":
        for artifact in report["artifacts"].values():
            print(f"{artifact['path']} ({artifact['bytes']:,} bytes)")
    print_excerpt(diagnostic)
    print(f"Run {run.name} · {raw}")
    return exit_code


def inspect(path: Path, keyword: str | None, context: int, full: bool) -> int:
    contents = clean_log(path)
    if full:
        print(contents, end="" if contents.endswith("\n") else "\n")
        return 0
    lines = contents.splitlines()
    if keyword is None:
        print_excerpt(diagnose(lines))
        print(path)
        return 0
    printed = 0
    for index, line in enumerate(lines):
        if keyword.casefold() in line.casefold():
            print_excerpt(excerpt(lines, index, context, context))
            printed += 1
            if printed == 3:
                print("First 3 matches shown.")
                break
    print(path if printed else f"No matches · {path}")
    return 0 if printed else 1


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="action", required=True)
    subcommands.add_parser("recipes", help="print the shared build recipe catalog")
    doctor = subcommands.add_parser("doctor")
    build_command = subcommands.add_parser("build")
    for command in (doctor, build_command):
        command.add_argument("--profile", choices=(PROFILE, PUBLIC_PROFILE))
        command.add_argument("--recipe", choices=tuple(load_recipes()), help="use a declared build configuration")
        command.add_argument("--run-id", help="use an allocated, empty build-runs directory")
        command.add_argument("--task-run-id", help="associate this report with a dev-task run")
    build_command.add_argument("--wifi-profile", type=Path, help="paired local expression/touch profile")
    build_command.add_argument("--procedural-face", action="store_true", help="render role emotions from live geometry")
    build_command.add_argument("--frame-deadline", action="store_true",
                               help="schedule the GFX task against the next animation deadline")
    build_command.add_argument("--display-lab", action="store_true", help="enable USB display regression actions")
    build_command.add_argument("--memo-first-open", action="store_true",
                               help="create memo widgets on first visit for the memory comparison")
    build_command.add_argument("--component-cache", type=Path, help="optional unmodified managed_components directory")
    build_command.add_argument("--efc-happy-directory", type=Path, help="EFC happy body clip and pinned S3 decoder files")
    from protocol.studio_sensor_lab import MODES
    build_command.add_argument("--sensor-lab", choices=MODES, help="enable one USB sensor experiment")
    inspect_run = subcommands.add_parser("inspect")
    inspect_run.add_argument("--run", default="latest")
    verify_run = subcommands.add_parser("verify", help="recheck the artifacts archived by one exact build run")
    verify_run.add_argument("--run", required=True)
    analyze = subcommands.add_parser("analyze")
    analyze.add_argument("--log", type=Path, required=True)
    for command in (inspect_run, analyze):
        options = command.add_mutually_exclusive_group()
        options.add_argument("--grep")
        options.add_argument("--full", action="store_true")
        command.add_argument("--context", default=3, type=int, choices=range(0, 11),
                             metavar="0–10")
    args = parser.parse_args()
    if args.action == "recipes":
        print(json.dumps(list(load_recipes().values()), ensure_ascii=False, indent=2))
        return 0
    if args.action == "verify":
        if not re.fullmatch(r"build-[a-z0-9_]+", args.run):
            verify_run.error("an exact build run ID is required")
        try:
            path = WORK / "build-runs" / args.run / "report.json"
            result = verify_build_report(path)
        except (OSError, ValueError, KeyError) as error:
            verify_run.exit(1, f"Artifact verification error: {error}\n")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    run_directory = None
    recipe = None
    if args.action in {"doctor", "build"}:
        recipe = resolve_recipe(args.recipe) if args.recipe else None
        if recipe is not None and args.profile is not None and args.profile != recipe["profile"]:
            parser.error("--profile differs from --recipe")
        args.profile = recipe["profile"] if recipe else args.profile or PROFILE
        if args.task_run_id and not re.fullmatch(r"task-[a-z0-9_]{8}", args.task_run_id):
            parser.error("invalid task run ID")
        if args.run_id:
            if not re.fullmatch(args.action + r"-[a-z0-9_]{8}", args.run_id):
                parser.error("invalid allocated run ID")
            run_directory = WORK / "build-runs" / args.run_id
            if not run_directory.is_dir() or any(run_directory.iterdir()):
                parser.error("--run-id must name an allocated, empty build-runs directory")
    if args.action == "build":
        if recipe is not None:
            if recipe["pairing"] == "loopback" and args.wifi_profile is not None:
                build_command.error("the loopback recipe generates its own pairing")
            if args.sensor_lab or args.efc_happy_directory:
                build_command.error("sensor and EFC experiments use the explicit --profile build entry")
            for name, enabled in recipe["features"].items():
                if getattr(args, name, False) and not enabled:
                    build_command.error(f"--{name.replace('_', '-')} differs from --recipe {args.recipe}")
                setattr(args, name, enabled)
        loopback = recipe is not None and recipe["pairing"] == "loopback"
        if args.profile == PROFILE and args.wifi_profile is None and not loopback:
            build_command.error("N32R16 build requires --wifi-profile")
        if args.memo_first_open and not args.display_lab:
            build_command.error("--memo-first-open requires --display-lab")
        if args.sensor_lab and args.profile != PROFILE:
            build_command.error("--sensor-lab requires the N32R16 profile")
        if args.frame_deadline and args.profile != PROFILE:
            build_command.error("--frame-deadline requires the N32R16 profile")
        if args.profile == PUBLIC_PROFILE and (args.wifi_profile or args.display_lab or args.procedural_face or args.frame_deadline or args.efc_happy_directory):
            build_command.error("--wifi-profile, --display-lab and --efc-happy-directory are for N32R16 builds")
    if args.action in {"doctor", "build"}:
        try:
            interpreter = firmware_python()
            if Path(interpreter) != Path(sys.executable):
                return subprocess.call([interpreter, "-B", str(Path(__file__).resolve()), *sys.argv[1:]])
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            detail = getattr(error, "stderr", None) or str(error)
            parser.exit(1, f"ESP-IDF Python lookup failed: {detail.strip()}\n")
        if args.action == "doctor":
            return execute(args.action, args.profile, recipe=recipe,
                           run_directory=run_directory, task_run_id=args.task_run_id)
        return execute(args.action, args.profile, wifi_profile=args.wifi_profile, display_lab=args.display_lab,
                       memo_first_open=args.memo_first_open, procedural_face=args.procedural_face,
                       frame_deadline=args.frame_deadline,
                       component_cache=args.component_cache, efc_happy_directory=args.efc_happy_directory,
                       sensor_lab=args.sensor_lab, recipe=recipe,
                       run_directory=run_directory, task_run_id=args.task_run_id)
    if args.action == "inspect":
        runs = WORK / "build-runs"
        if args.run == "latest":
            # A run becomes inspectable after its report has been written.
            completed = [path for path in runs.glob("build-*/report.json")
                         if "exit_code" in json.loads(path.read_bytes())]
            if not completed:
                parser.error("no completed build run")
            receipt = max(completed, key=lambda entry: entry.stat().st_mtime_ns)
        else:
            if not re.fullmatch(r"(?:build|doctor)-[a-z0-9_]+", args.run):
                parser.error("invalid run ID")
            receipt = runs / args.run / "report.json"
        if not receipt.is_file():
            parser.error(f"no completed run with ID {args.run}")
        path = receipt.with_name("clean.log")
        if not path.is_file():
            path = receipt.with_name("raw.log")
        if args.grep is None and not args.full:
            report = json.loads(receipt.read_bytes())
            if "exit_code" not in report:
                print(f"{report['run']} running · {report['stage']} · {report['raw_log']}")
                return 0
            state = "failed" if report["exit_code"] else "passed"
            print(f"{report['profile']} {report['action']} {state} · {report['stage']}"
                  f" · {report['warning_count']} warnings")
            print_excerpt(report["diagnostic"])
            print(f"Run {report['run']} · {path}")
            return 0
    else:
        path = args.log.resolve()
    if not path.is_file():
        parser.error(f"log not found: {path}")
    return inspect(path, args.grep, args.context, args.full)


if __name__ == "__main__":
    raise SystemExit(main())
