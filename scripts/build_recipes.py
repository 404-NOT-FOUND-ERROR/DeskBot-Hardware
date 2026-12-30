"""Shared build recipes, input fingerprints and archived artifact verification."""

from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "contracts/build-recipes.v1.json"
DAILY_REFERENCE = ROOT / "artifacts/display-clock-e3f9d3/firmware-build-report.json"
BOOT_COMPONENT = "bootloader_components/deskbot_release/CMakeLists.txt"
BOOT_IMAGE = "bootloader/bootloader.bin"
TABLE = "partition_table/partition-table.bin"
BOOT_CONFIG = "bootloader/config/sdkconfig.json"
PROTECTED = (BOOT_IMAGE, TABLE, "srmodels/srmodels.bin", "ota_data_initial.bin",
             "flasher_args.json", BOOT_CONFIG)
FEATURES = {"procedural_face", "frame_deadline", "display_lab", "memo_first_open"}
BUILD_INPUTS = (
    "contracts/build-recipes.v1.json", "scripts/build_recipes.py", "scripts/idf-build.py",
    "tests/requirements-firmware-build.txt",
    "scripts/build_log.py", "scripts/preflight-deskbot-toolchain.ps1", "scripts/build-body.ps1",
    "scripts/build-expression-e1-26-body.py", "scripts/prepare-n32r16-display.py",
    "scripts/audit-expression-package-candidate.py",
    "scripts/e3c3b_display_dma.py", "scripts/touch_feedback_diagnostic.py",
    "scripts/prepare-body-wifi.py", "scripts/prepare-wifi-expression.py", "scripts/prepare-head-touch-wifi.py",
    "assets/procedural-face/motion.json", "scripts/build-procedural-face.py",
    "artifacts/display-clock-e3f9d3/firmware-build-report.json",
    "artifacts/layered-face-20261124-r8/report.json",
    "artifacts/layered-face-20261124-r8/deskbot-roles.json",
    "artifacts/layered-face-20261124-r8/assets-8m.bin",
)


def firmware_python():
    """Use the same toolchain selection for CLI, task and host fallback."""
    if os.name != "nt" or os.environ.get("IDF_PYTHON_ENV_PATH") == sys.prefix:
        return sys.executable
    probe = subprocess.check_output(
        ["powershell.exe", "-NoProfile", "-NonInteractive",
         "-File", str(ROOT / "scripts/preflight-deskbot-toolchain.ps1"), "-Mode", "IdfPython"],
        cwd=ROOT, encoding="utf-8-sig", errors="replace", stderr=subprocess.PIPE,
    ).strip()
    if not Path(probe).is_file():
        raise ValueError("could not locate ESP-IDF Python from the toolchain preflight")
    return probe


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def valid_features(recipe):
    features = recipe["features"]
    # Earlier v1 receipts and the daily builds have no sample-page option.
    return (set(features) == FEATURES or
            set(features) == FEATURES | {"sample_pages"} and recipe["pairing"] == "loopback"
            and features["sample_pages"] is True)


def load_recipes():
    catalog = json.loads(CATALOG.read_bytes())
    if catalog.get("schema") != "deskbot.build_recipes/v1":
        raise ValueError("unsupported build recipe catalog")
    recipes = {}
    for recipe in catalog["recipes"]:
        name = recipe["id"]
        features = recipe["features"]
        if (name in recipes or recipe["profile"] != "body-n32r16"
                or recipe["pairing"] not in {"local", "loopback"}
                or not valid_features(recipe) or any(type(value) is not bool for value in features.values())
                or features["memo_first_open"] and not features["display_lab"]):
            raise ValueError(f"invalid build recipe: {name}")
        recipes[name] = recipe
    return recipes


def resolve_recipe(recipe_id):
    recipe = load_recipes().get(recipe_id)
    if recipe is None:
        raise ValueError(f"unknown build recipe: {recipe_id}")
    return recipe


def local_pairing(path):
    path = path.resolve(strict=True)
    if not path.is_relative_to((ROOT / "tmp").resolve()):
        raise ValueError("--wifi-profile must be under the repository tmp directory")
    # Contents are hashed locally. Only the directory and combined digest enter the task record.
    inputs = {}
    for channel, header in (("expression", "wifi_expression.local.h"), ("touch", "head_touch_wifi.local.h")):
        folder = path / channel
        receiver = json.loads((folder / "receiver.json").read_bytes())
        if receiver.get("lab") is not False:
            raise ValueError("the local recipe requires a device pairing with lab=false")
        credentials = (receiver["token_file"], receiver["cert_file"])
        for name in credentials:
            if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+\.[A-Za-z0-9]+", name)
                    or name in {"receiver.json", header}):
                raise ValueError(f"expected a local file in the {channel} profile")
        for name in ("receiver.json", header, *credentials):
            candidate = (folder / name).resolve(strict=True)
            if not candidate.is_relative_to(path):
                raise ValueError(f"expected a local file in the {channel} profile")
            inputs[f"{channel}/{name}"] = digest(candidate)
    fingerprint = sha256(json.dumps(inputs, sort_keys=True).encode("utf-8")).hexdigest()
    return {"path": path.relative_to(ROOT).as_posix(), "sha256": fingerprint}


def task_build_inputs():
    # Match the builder's tracked and nonignored source selection, including local work in progress.
    result = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
         "firmware/body", "firmware/releases/esp_vocat_n32r16", "protocol"],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip() or "Git could not list firmware inputs")
    names = {name for name in result.stdout.decode("utf-8").split("\0") if name and (ROOT / name).is_file()}
    names.update(BUILD_INPUTS)
    return {name: digest(ROOT / name) for name in sorted(names)}


def verify_build_report(path, *, recipe=None, task_run_id=None):
    """Recheck artifacts from the recorded build run."""
    path = path.resolve(strict=True)
    report = json.loads(path.read_bytes())
    if (not isinstance(report, dict) or report.get("schema") != "deskbot.idf_build/v1" or report.get("action") != "build"
            or report.get("exit_code") != 0 or report.get("stage") != "verification"
            or report.get("run") != path.parent.name):
        raise ValueError("expected a completed and verified build report")
    if task_run_id is not None and report.get("task_run_id") != task_run_id:
        raise ValueError("build report belongs to a different task")
    recorded_recipe = report.get("recipe")
    if recipe is not None and (recorded_recipe != recipe or report.get("recipe_catalog_sha256") != digest(CATALOG)):
        raise ValueError("build report differs from the selected recipe")
    if recorded_recipe and (report.get("profile") != recorded_recipe["profile"]
                            or not valid_features(recorded_recipe)
                            or report.get("sample_pages", False) is not recorded_recipe["features"].get("sample_pages", False)
                            or any(report.get(key) is not value for key, value in recorded_recipe["features"].items())
                            or report.get("sensor_lab") or report.get("efc_happy_directory")):
        raise ValueError("build report differs from its recorded recipe")
    artifacts = report.get("artifacts", {})
    if not artifacts:
        raise ValueError("build report has no archived artifacts")
    verified = {}
    for name, artifact in artifacts.items():
        archive_path = artifact.get("archive_path", artifact["path"])
        candidate = (path.parent / archive_path).resolve(strict=True)
        if (not candidate.is_relative_to(path.parent) or candidate.stat().st_size != artifact["bytes"]
                or digest(candidate) != artifact["sha256"]):
            raise ValueError(f"archived artifact differs from the build report: {name}")
        verified[name] = candidate
    if report["profile"] == "body-n32r16":
        target = report["release_target"]
        # Older reports predate the descriptor pin and contain only the flags.
        component = f"firmware/releases/esp_vocat_n32r16/{BOOT_COMPONENT}"
        if "protected_sha256" in report or component in report.get("release_inputs", {}):
            reference = json.loads(DAILY_REFERENCE.read_bytes())["artifacts"]
            expected = {name: reference[name]["sha256"] for name in PROTECTED}
            if (report.get("protected_sha256") != expected
                    or report.get("protected_equal") != dict.fromkeys(PROTECTED, True)
                    or report.get("bootloader_idf_label") != "v5.5.5-dirty"):
                raise ValueError("protected N32R16 artifacts differ from the release reference")
        replacements = report.get("compiled_replacements", {})
        expected_replacements = {"esp_udp.cc", "lv_mem_core_clib.c", "lvgl_bridge_v9.c"}
        if "lcd_color_dma" in report:
            expected_replacements.add("esp_lcd_panel_io_spi.c")
            reserved = report.get("sensor_lab") == "csi"
            if report["lcd_color_dma"] != {"reserved_at_startup": reserved,
                                           "bytes_per_slot": 2048 if reserved else None, "queue_depth": 2}:
                raise ValueError("LCD DMA policy differs from the selected build mode")
        table = artifacts.get(TABLE, {})
        app = artifacts.get("xiaozhi.bin", {})
        elf = artifacts.get("xiaozhi.elf", {})
        if (report["app_headroom_bytes"] < target["minimum_app_headroom_bytes"]
                or not report.get("protected_equal") or not all(report["protected_equal"].values())
                or table.get("sha256") != target["partition_table_sha256"]
                or not app or elf.get("sha256") != report["app_elf_sha256"]
                or set(replacements) != expected_replacements
                or any(item.get("path") != f"deskbot-display/{name}"
                       or not re.fullmatch(r"[a-f0-9]{64}", item.get("sha256", ""))
                       for name, item in replacements.items())):
            raise ValueError("N32R16 artifact or compiled-component verification is incomplete")
        for item in replacements.values():
            archived_source = artifacts.get(item["path"])
            if recorded_recipe or "lcd_color_dma" in report or archived_source is not None:
                if not archived_source or archived_source["sha256"] != item["sha256"]:
                    raise ValueError(f"missing or mismatched compiled source: {item['path']}")
        receipt = json.loads(verified["report.json"].read_bytes())
        if (receipt.get("app_elf_sha256") != report["app_elf_sha256"]
                or receipt.get("sample_pages", False) is not report.get("sample_pages", False)
                or receipt.get("app") != {key: app[key] for key in ("bytes", "sha256")}
                or "lcd_color_dma" in report and receipt.get("lcd_color_dma") != report["lcd_color_dma"]
                or recorded_recipe is not None
                and (receipt.get("recipe") != recorded_recipe
                     or receipt.get("task_run_id") != report.get("task_run_id")
                     or receipt.get("lab") is not (recorded_recipe["pairing"] == "loopback"))):
            raise ValueError("installation receipt differs from the build configuration")
    return {
        "result": "passed", "build_run": report["run"], "profile": report["profile"],
        "recipe": report.get("recipe", {}).get("id"), "task_run_id": report.get("task_run_id"),
        "app_elf_sha256": report.get("app_elf_sha256"),
        "app_headroom_bytes": report.get("app_headroom_bytes"),
        "compiled_replacements": report.get("compiled_replacements", {}),
        "artifact_count": len(artifacts), "build_report_sha256": digest(path),
    }
