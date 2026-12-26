"""Offline references to registered round-screen features. No device or task input."""

import csv
from hashlib import sha256
import json
import re
import struct

from scripts.build_log import ROOT
from scripts.build_recipes import load_recipes
from scripts.dev_module_checks import load_modules


SCHEMA = "deskbot.feature_share/v2"
FEATURE_SCHEMA = "deskbot.feature_share/v1"
TARGET = ROOT / "firmware/releases/esp_vocat_n32r16/target.json"
PARTITIONS = TARGET.with_name("partitions.csv")
# The guide uses the same field names and diagnostics as the receiving CLI.
FIELDS = {
    "module": "负责模块", "revision": "功能版本", "capabilities": "能力依赖",
    "screen": "圆屏尺寸", "target": "芯片与板型", "flash_bytes": "Flash 容量",
    "psram_bytes": "PSRAM 容量", "assets": "资源分区", "app": "应用分区与预留",
    "partition_table_sha256": "分区表版本", "recipes": "构建配置", "shape": "配套形态",
}
SHAPE_FIELDS = {
    "role_id": "角色", "format": "渲染格式", "canvas": "画布", "semantics": "表情数量",
    "master_canvas": "母版画布", "source_revision": "素材版本",
    "binary_bytes": "动作大小", "binary_sha256": "动作内容",
    "package_bytes": "资源包大小", "package_sha256": "资源包内容",
    "image_sha256": "资源镜像", "required_capabilities": "播放能力",
    "build_recipes": "形态构建配置",
}


def read_partition_map(path=PARTITIONS):
    with path.open(encoding="utf-8", newline="") as source:
        return [
            {"name": row[0], "offset": int(row[3], 0), "bytes": int(row[4], 0)}
            for row in csv.reader(source) if row and not row[0].lstrip().startswith("#")
        ]


def board_requirements(target, partitions):
    by_name = {p["name"]: p for p in partitions}
    assets = target["assets"]
    app = by_name["ota_0"]
    if (len(by_name) != len(partitions)
            or any(by_name[assets["name"]][k] != assets[k] for k in ("offset", "bytes"))
            or not 0 < assets["soft_limit_bytes"] <= assets["bytes"]
            or not 0 < target["minimum_app_headroom_bytes"] < app["bytes"]
            or any(p["offset"] < 0 or p["bytes"] <= 0 or
                   p["offset"] + p["bytes"] > target["flash_bytes"] for p in partitions)):
        raise ValueError("板型容量与分区表不一致，请核对 target.json 和 partitions.csv")
    return {
        "target": {k: target[k] for k in ("id", "chip", "board")},
        "flash_bytes": target["flash_bytes"], "psram_bytes": target["psram_bytes"],
        "assets": {k: assets[k] for k in ("name", "offset", "bytes", "soft_limit_bytes")},
        "app": {**app, "minimum_headroom_bytes": target["minimum_app_headroom_bytes"]},
        "partition_table_sha256": target["partition_table_sha256"],
    }


def shape_reference(report_path, capacity, profile, recipes):
    """Reconcile the local build report with the bytes in the registered resource image."""
    from protocol.studio_resource_package import extract_package, load_legacy_tools

    report = json.loads(report_path.read_bytes())
    image = report_path.with_name("assets-8m.bin").read_bytes()
    package = extract_package(image, capacity)
    package_hash = sha256(package).hexdigest()
    if (report["schema"] != "deskbot.layered_face_build/v1" or len(package) != report["package_bytes"]
            or report["partition_free_bytes"] != capacity - len(package)
            or sha256(image).hexdigest() != report["image_sha256"]):
        raise ValueError("资源镜像与分层表情报告不一致")
    parser, _ = load_legacy_tools()
    members = parser.parse_package_bytes(package, modern=False)["members"]
    raw = members["deskbot-roles.json"]
    graph = json.loads(raw)
    renderer = graph["renderer"]
    binary = members["face-motion.dfm"]
    if (graph["schema"] != "deskbot.layered_role/v1" or sha256(raw).hexdigest() != report["graph_sha256"]
            or raw != report_path.with_name("deskbot-roles.json").read_bytes()
            or [graph["default_role_id"]] != report["role_ids"]
            or graph["required_capabilities"] != report["required_capabilities"]
            or renderer["file"] != "face-motion.dfm" or renderer["format"] != "DFM1"
            or len(binary) < 64 or len(binary) != report["binary_bytes"]
            or binary != report_path.with_name("face-motion.dfm").read_bytes()
            or not sha256(binary).hexdigest() == renderer["sha256"] == report["binary_sha256"]):
        raise ValueError("角色或动作文件与分层表情报告不一致")
    magic, version, side, length, clips = struct.unpack_from("<4sHH4xI8xI", binary)
    role = next((r for r in graph["roles"] if r["id"] == graph["default_role_id"]), None)
    if (not role or (magic, version, length) != (b"DFM1", 1, len(binary))
            or not side == renderer["canvas"] == report["canvas"]
            or not clips == role["expressions"] == report["semantics"]):
        raise ValueError("DFM1 画布或表情数量与角色声明不一致")
    return {
        "role_id": role["id"], "format": renderer["format"],
        "canvas": {"width": report["canvas"], "height": report["canvas"]},
        "master_canvas": {"width": report["master_canvas"], "height": report["master_canvas"]},
        **{k: report[k] for k in (
            "semantics", "source_revision", "binary_bytes", "binary_sha256", "package_bytes",
            "image_sha256", "required_capabilities",
        )},
        "package_sha256": package_hash,
        # prepare_daily_profile stages the R8 image for this profile. The homepage
        # procedural renderer switch is independent of the resource image.
        "build_recipes": [name for name, item in recipes.items() if item["profile"] == profile],
    }


def share_catalog(features, *, include_shape=True):
    """Project public fields only, never copy an implementation or local profile into a share."""
    board = board_requirements(json.loads(TARGET.read_bytes()), read_partition_map())
    recipes = load_recipes()
    shape = None
    if include_shape:
        module = load_modules()["expression-workbench"]
        source = module["sources"]["r8_manifest"]
        shape = shape_reference(ROOT / source, board["assets"]["bytes"],
                                module["build_profile"], recipes)
    manifests = {}
    for key, feature in features.items():
        builds = {}
        for name in feature["build_recipes"]:
            recipe = recipes[name]
            builds[name] = {"profile": recipe["profile"], "features": recipe["features"]}
        screen = {k: feature["screen"][k] for k in ("width", "height")}
        if shape and screen != shape["canvas"]:
            raise ValueError(f"{key} 的圆屏尺寸与配套形态画布不一致")
        manifests[key] = {
            "schema": SCHEMA if shape else FEATURE_SCHEMA, "feature": key, "module": feature["module"],
            "revision": feature["revision"], "capabilities": feature["capabilities"],
            "screen": screen, **board, "recipes": builds,
        }
        if shape:
            manifests[key]["shape"] = shape
    catalog = {"schema": SCHEMA, "feature_schema": FEATURE_SCHEMA, "fields": FIELDS,
               "manifests": manifests, "shape_fields": SHAPE_FIELDS}
    if shape:
        catalog["shape_report"] = source
        catalog["shape_preview"] = (ROOT / source).with_name("index.html").relative_to(ROOT).as_posix()
    return catalog


def compare_share(data, catalog, recipe=None):
    """Match a reference exactly before resolving a local preview or suggesting a build."""
    if (not isinstance(data, dict) or data.get("schema") not in (SCHEMA, FEATURE_SCHEMA)
            or not isinstance(data.get("feature"), str)):
        raise ValueError("请选择 ESPDesign 导出的功能清单（v1 功能或 v2 功能与形态）")
    local = catalog["manifests"].get(data["feature"])
    if local is None:
        raise ValueError("本机尚未登记这个功能，请同步作品对应的项目版本")
    if data["schema"] == FEATURE_SCHEMA:
        local = {**local, "schema": FEATURE_SCHEMA}
        local.pop("shape", None)
    elif "shape" not in local or "shape" not in data:
        raise ValueError("v2 清单需要配套形态，请核对本机资源和清单字段")
    if data.keys() != local.keys():
        raise ValueError("清单字段有变化，请从分享页重新导出")

    def matches(actual, expected):
        # In particular, a numeric 1 is not a recipe's boolean switch.
        if isinstance(expected, dict):
            return (isinstance(actual, dict) and actual.keys() == expected.keys()
                    and all(matches(actual[k], v) for k, v in expected.items()))
        if isinstance(expected, int) and not isinstance(expected, bool):
            return type(actual) in (int, float) and actual == expected
        return type(actual) is type(expected) and actual == expected

    issues = [k for k in FIELDS if k in local and not matches(data[k], local[k])]
    builds = [key for key in local["recipes"]
              if "shape" not in local or key in local["shape"]["build_recipes"]]
    selected = recipe if recipe is not None else next(iter(builds), None)
    result = {
        "feature": local["feature"], "revision": local["revision"], "differences": issues,
        "preview": not issues, "recipes": builds, "recipe": selected,
        "compatible": not issues and selected in builds,
    }
    if "shape" in local:
        received = data["shape"]
        board_fields = {"screen", "target", "flash_bytes", "psram_bytes", "assets", "partition_table_sha256"}
        result["shape"] = {
            "matched": "shape" not in issues, "role_id": local["shape"]["role_id"],
            "differences": [k for k in SHAPE_FIELDS if not isinstance(received, dict)
                            or k not in received or not matches(received[k], local["shape"][k])],
            "package_bytes": local["shape"]["package_bytes"],
            "partition_free_bytes": local["assets"]["bytes"] - local["shape"]["package_bytes"],
            "compatible": not board_fields.union({"shape", "recipes"}).intersection(issues)
                          and selected in local["shape"]["build_recipes"],
        }
        if isinstance(received, dict) and received.keys() - SHAPE_FIELDS.keys():
            result["shape"]["differences"].append("fields")
    revision = data["revision"]
    if "revision" in issues and isinstance(revision, str) and re.fullmatch(r"[0-9a-f]{64}", revision):
        result["received_revision"] = revision
    ids = data["capabilities"]
    if ("capabilities" in issues and isinstance(ids, list)
            and all(isinstance(c, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,63}", c) for c in ids)
            and len(ids) == len(set(ids))):
        result["capability_delta"] = {
            "only_in_share": [c for c in ids if c not in local["capabilities"]],
            "only_local": [c for c in local["capabilities"] if c not in ids],
        }
    return result
