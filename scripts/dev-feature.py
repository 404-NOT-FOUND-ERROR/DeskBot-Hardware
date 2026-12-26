#!/usr/bin/env python3
"""Look up, preview, check or share a registered round-screen feature."""

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.build_log import ROOT, WORK, write_json
from scripts.dev_features import brief, create_draft, feature_index, import_idea, register_draft
from scripts.dev_module_checks import check_registered, load_modules
from scripts.feature_share import FIELDS, SCHEMA, SHAPE_FIELDS, compare_share, share_catalog


def receive(path, index, recipe, as_json):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        catalog = share_catalog(index, include_shape=isinstance(data, dict) and data.get("schema") == SCHEMA)
        result = compare_share(data, catalog, recipe)
    except (ValueError, RecursionError, OSError, KeyError) as error:
        reason = "请打开完整的 UTF-8 功能清单 JSON" if isinstance(
            error, (json.JSONDecodeError, UnicodeError, RecursionError)) else str(error)
        print(json.dumps({"compatible": False, "preview": False, "error": reason},
                         ensure_ascii=False) if as_json else reason)
        return 2
    item = index[result["feature"]]
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif result["differences"]:
        print("与本机有差异 · " + "、".join(FIELDS[k] for k in result["differences"]))
        if "shape" in result["differences"]:
            print("形态差异 · " + "、".join(SHAPE_FIELDS.get(k, "清单字段") for k in result["shape"]["differences"]))
        if "received_revision" in result:
            print(f"收到的版本 {result['received_revision'][:10]} · 本机版本 {result['revision'][:10]}")
        delta = result.get("capability_delta", {})
        for key, label in (("only_in_share", "收到的作品多用到"), ("only_local", "本机作品多用到")):
            if delta.get(key):
                print(label + " · " + "、".join(delta[key]))
        print("同步作品对应的项目版本，再核对清单。")
    else:
        print(f"{item['name']} · 本机同版 · {item['revision'][:10]}")
        if shape := result.get("shape"):
            print(f"配套形态同版 · {shape['role_id']} · 资源包 {shape['package_bytes']:,} B")
        if result["compatible"]:
            print(f"构建条件相符 · {result['recipe']} · 实际余量按构建报告核对")
        else:
            print("所选配置未收录此功能。可用配置 · " + (", ".join(result["recipes"]) or "仅电脑预览"))
        print(item["commands"]["preview"])
        print(item["commands"]["check"])
    return 0 if result["compatible"] else 1


def main():
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("feature", nargs="?", help="feature ID, omit to list runnable features")
    parser.add_argument("action", nargs="?", choices=("show", "preview", "check", "draft", "register", "share"), default="show")
    parser.add_argument("--json", action="store_true", help="print a contract, share or compatibility result")
    parser.add_argument("--id", help="new feature ID for draft")
    parser.add_argument("--name", help="new feature name for draft")
    parser.add_argument("--request", help="desired user experience for draft")
    parser.add_argument("--from-idea", type=Path, help="create a new draft from an ESPDesign idea JSON file")
    parser.add_argument("--validate-share", type=Path, help="compare a feature share with this checkout")
    parser.add_argument("--feature-only", action="store_true", help="share the tool without a companion shape")
    parser.add_argument("--recipe", help="check the receiving build recipe with --validate-share")
    args = parser.parse_args()
    if args.feature_only and (args.action != "share" or not args.feature):
        parser.error("--feature-only applies to <id> share")
    if args.recipe is not None and args.validate_share is None:
        parser.error("--recipe applies to --validate-share")
    if args.validate_share is not None and (args.feature or args.from_idea is not None):
        parser.error("use --validate-share <file> [--recipe <id>] [--json]")
    if args.action != "draft" and any(value is not None for value in (args.id, args.name, args.request)):
        parser.error("--id, --name and --request apply to draft")
    try:
        if args.from_idea is not None:
            if args.feature or args.json or args.action != "show":
                parser.error("use --from-idea <file> on its own")
            print(import_idea(json.loads(args.from_idea.read_bytes())) / "README.md")
            return 0
        if args.json and args.action not in ("show", "share"):
            parser.error("--json is available with show, share or --validate-share")
        if args.action == "register":
            print(brief(register_draft(args.feature)))
            return 0
        modules = load_modules()
        index = feature_index(modules=modules)
        if args.validate_share is not None:
            return receive(args.validate_share, index, args.recipe, args.json)
        if not args.feature:
            for key, item in index.items():
                print(f"{key} · {item['name']} · {item['page']} · {item['module']}")
            return 0
        if args.feature not in index:
            parser.error("No runnable template. Available: " + ", ".join(index))
        feature = index[args.feature]
        if args.action == "share":
            share = share_catalog(index, include_shape=not args.feature_only)["manifests"][args.feature]
            if args.json:
                print(json.dumps(share, ensure_ascii=False, indent=2))
            else:
                output = WORK / "features" / args.feature / (args.feature + ".share.json")
                output.parent.mkdir(parents=True, exist_ok=True)
                write_json(output, share)
                print(output)
            return 0
        if args.action == "show":
            print(json.dumps(feature, ensure_ascii=False, indent=2) if args.json else brief(feature))
            return 0
        if args.action == "draft":
            print(create_draft(feature, args.id, args.name, args.request) / "README.md")
            return 0
        if args.action == "preview":
            from scripts.display_menu_preview import build_preview
            folder = WORK / "features" / feature["id"]
            output = build_preview(folder / "index.html", ROOT / feature["layout"], start_page=feature["page"])
            write_json(folder / "feature.json", feature)
            (folder / "README.md").write_text(brief(feature) + "\n", encoding="utf-8")
            print(output)
            return 0
        return check_registered(modules[feature["module"]], feature=feature)
    except (ValueError, KeyError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    sys.exit(main())
