"""Resolve a feature from the ESPDesign catalog, module index and compiled tool scenes."""

from __future__ import annotations

import ast
import json
import re
import tempfile
from pathlib import Path

from scripts.build_log import ROOT, WORK, write_json
from scripts.build_recipes import load_recipes
from scripts.dev_module_checks import feature_revision, load_modules
from scripts.display_menu_contract import build_contract


CATALOG = ROOT / "docs/esp-design/capability-plan.json"
FEATURE_ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
IDEA_SCHEMA = "deskbot.feature_idea/v1"
RESERVED_ID = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])")


def check_target(module, key, entry):
    path, _, case = entry.partition("::")
    if entry not in module["check"] and path not in module["check"]:
        raise ValueError(f"{key}: check outside {module['id']}: {entry}")
    if not (ROOT / path).is_file():
        raise ValueError(f"{key}: missing test {entry}")
    if case or "::" in entry:
        tree = ast.parse((ROOT / path).read_bytes(), filename=path)
        if not any(f"{cls.name}.{fn.name}" == case for cls in tree.body if isinstance(cls, ast.ClassDef)
                   for fn in cls.body if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))):
            raise ValueError(f"{key}: missing test method {entry}")


def feature_roles(spec):
    """The page, state owner, event entry points and declared shared sources."""
    return tuple(dict.fromkeys([spec["source"], spec["owner"], *spec["entries"], *spec.get("shared", [])]))


def resolve_feature(template, modules, contract, layout):
    """Only declared implementations get a runnable entry. All paths come from the module index."""
    key = template["id"]
    spec = template["runtime"]
    module = modules[template["module"]]
    files = {**module["interfaces"], **module["sources"]}
    if not FEATURE_ID.fullmatch(key):
        raise ValueError(f"Invalid feature ID: {key}")
    required = ("page", "scene", "source", "owner", "state", "cancel", "resources", "try",
                "events", "entries", "checks")
    for field in required:
        if not spec.get(field):
            raise ValueError(f"{key}: missing runtime.{field}")
    pages = [*layout["scenes"], *layout.get("sample_pages", [])]
    page = next((p for p in pages if p["id"] == spec["page"]), None)
    scene = spec["scene"]
    if not page or not page.get("in_swipe_cycle") or scene not in contract["scenes"]:
        raise ValueError(f"{key}: invalid page or tool scene {spec['page']}/{scene}")
    if files.get(spec["source"]) != (Path(contract["source"]).parent / page["source"]).as_posix():
        raise ValueError(f"{key}: {spec['source']} does not implement {page['id']}")
    sources = {}
    contents = {}
    for role in feature_roles(spec):
        if role not in files:
            raise ValueError(f"{key}: unregistered source {role}")
        sources[role] = files[role]
        contents[role] = (ROOT / files[role]).read_text(encoding="utf-8")

    def require_symbol(role, symbol):
        if not re.search(r"(?<![\w.])" + re.escape(symbol) + r"(?![\w.])", contents[role]):
            raise ValueError(f"{key}: missing {symbol} in {sources[role]}")

    for role, symbols in spec["entries"].items():
        for symbol in symbols:
            require_symbol(role, symbol)
    if storage := spec.get("storage"):
        if len(storage) != 2 or not all(f'"{name}"' in contents[spec["owner"]] for name in storage):
            raise ValueError(f"{key}: storage differs from {spec['owner']}")

    objects = {}
    for kind in ("bindings", "events"):
        for name, expected in spec.get(kind, {}).items():
            obj = contract["scenes"][scene].get(name, {})
            value = obj.get("bind") if kind == "bindings" else obj.get("event", {}).get("handler")
            if not expected or value != expected:
                raise ValueError(f"{key}: expected {scene}.{name} → {expected}, got {value}")
            if kind == "events":
                require_symbol(spec["source"], expected)
            objects[name] = obj
    parameters = {label: layout["tool_ui"][scene][name] for name, label in spec.get("parameters", {}).items()}
    for entry in spec["checks"]:
        check_target(module, key, entry)

    return {
        "id": key, "name": template["name"], "module": module["id"],
        "sample_page": page in layout.get("sample_pages", []),
        "capabilities": template["capabilities"], "request": template["request"],
        "acceptance": template["check"], "layout": contract["source"], "screen": contract["screen"],
        "files": sources, "objects": objects, "values": parameters,
        **{k: spec[k] for k in ("page", "scene", "source", "owner", "state", "resources", "cancel",
                                  "try", "entries", "checks", "storage") if k in spec},
        "commands": {action: f"python scripts/dev-feature.py {key} {action}"
                     for action in ("show", "preview", "check", "draft")},
    }


def feature_index(catalog=None, modules=None, contract=None):
    catalog = catalog if catalog is not None else json.loads(CATALOG.read_bytes())
    modules = modules if modules is not None else load_modules()
    contract = contract if contract is not None else build_contract()
    layout = json.loads((ROOT / contract["source"]).read_bytes())
    recipes = load_recipes()
    capabilities = {item["id"] for item in catalog["capabilities"]}
    features = {}
    seen = set()
    for template in catalog["templates"]:
        key = template["id"]
        if key in seen or template["module"] not in modules or not set(template["capabilities"]) <= capabilities:
            raise ValueError(f"Duplicate ID, unknown module or capability in {key}")
        seen.add(key)
        if "runtime" in template:
            feature = resolve_feature(template, modules, contract, layout)
            feature["build_recipes"] = [
                name for name, recipe in recipes.items()
                if not feature["sample_page"] or recipe["features"].get("sample_pages")
            ]
            feature["revision"] = feature_revision(feature)
            features[key] = feature
    for module in modules.values():
        preview = module.get("preview_feature")
        if preview and features.get(preview, {}).get("module") != module["id"]:
            raise ValueError(f"{module['id']}: unknown preview feature {preview}")
    return features


def brief(feature):
    f = feature
    lines = [
        f["request"], "所用能力 · " + " + ".join(f["capabilities"]),
        f"圆屏 · {f['page']} / {f['scene']} · {f['layout']}",
        ("样板构建" if f["sample_page"] else "构建配置") + " · " + (", ".join(f["build_recipes"]) or "仅电脑预览"),
        f"状态 · {f['state']}", f"取消 · {f['cancel']}", f"资源 · {f['resources']}",
    ]
    if f.get("storage"):
        lines.append("NVS · " + "/".join(f["storage"]))
    for name, obj in f["objects"].items():
        event = obj.get("event")
        target = f"{event['code']} → {event['handler']}" if event else obj["bind"]
        lines.append(f"{f['scene']}.{name} {obj['rect']} → {target}")
    for label, value in f["values"].items():
        lines.append(f"{label} · {value}")
    for role, path in f["files"].items():
        entries = ", ".join(f["entries"].get(role, []))
        lines.append(f"{role} · {path}" + (f" · {entries}" if entries else ""))
    lines.extend([f"电脑试用 · {f['try']}", *(f["commands"][k] for k in ("show", "preview", "check")),
                  f"模块 · python scripts/dev-module.py {f['module']}",
                  ("实机验收计划" if f["sample_page"] else "实机验收") + " · " + f["acceptance"]])
    return "\n".join(lines)


def register_draft(key, *, parent=None, catalog_path=CATALOG):
    """Resolve the whole draft before publishing its runtime to the shared catalog."""
    if not key or not FEATURE_ID.fullmatch(key):
        raise ValueError("register needs the draft ID")
    source = (parent if parent is not None else WORK / "feature-drafts") / key / "template.json"
    raw = catalog_path.read_bytes()
    plan = json.loads(raw)
    if any(item["id"] == key for item in plan["templates"]):
        raise ValueError(f"Feature already registered: {key}")
    item = json.loads(source.read_bytes())
    if not isinstance(item, dict) or item.get("id") != key:
        raise ValueError(f"{key}: draft ID differs from its folder")
    fields = ("name", "request", "story", "existing", "next", "check", "module")
    for field in fields:
        if not isinstance(item.get(field), str) or not item[field].strip():
            raise ValueError(f"{key}: missing {field}")
    for field in ("steps", "capabilities"):
        values = item.get(field)
        if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError(f"{key}: missing {field}")
    if not isinstance(item.get("runtime"), dict):
        raise ValueError(f"{key}: missing runtime")
    plan["templates"].append(item)
    feature = feature_index(plan)[key]
    # Preserve the compact format and reviews of unrelated entries.
    text = raw.decode("utf-8")
    marker = re.search(r'"templates"\s*:\s*\[', text)
    if not marker:
        raise ValueError("Missing templates array")
    start = marker.end() - 1
    _, end = json.JSONDecoder().raw_decode(text, start)
    prefix = text[:end - 1].rstrip()
    gap = text[len(prefix):end - 1]
    newline = "\r\n" if "\r\n" in text else "\n"
    encoded = newline.join("    " + line for line in json.dumps(item, ensure_ascii=False, indent=2).splitlines())
    content = prefix + ("," if len(plan["templates"]) > 1 else "") + newline + encoded + gap + text[end - 1:]
    if json.loads(content) != plan:
        raise ValueError("Cannot append the template to this catalog")
    with tempfile.NamedTemporaryFile(dir=catalog_path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(content.encode("utf-8"))
    try:
        if catalog_path.read_bytes() != raw:
            raise ValueError("Feature catalog changed while registering. Retry with its latest contents.")
        temporary.replace(catalog_path)
    finally:
        temporary.unlink(missing_ok=True)
    return feature


def import_idea(data, *, parent=None):
    """Resolve a creator's choices against the local catalog. Implementation stays local."""
    fields = {"schema", "base", "id", "name", "request", "capabilities", "check"}
    if not isinstance(data, dict) or set(data) != fields or data.get("schema") != IDEA_SCHEMA:
        raise ValueError("Expected an ESPDesign feature idea (deskbot.feature_idea/v1)")
    if not all(isinstance(data[k], str) for k in fields - {"capabilities"}):
        raise ValueError("Invalid idea fields")
    base = feature_index().get(data["base"])
    if not base:
        raise ValueError("Choose a runnable reference feature")
    selected = data["capabilities"]
    if not isinstance(selected, list):
        raise ValueError("Expected a list of capabilities")
    return create_draft(base, data["id"], data["name"], data["request"], parent=parent,
                        capabilities=selected, check=data["check"])


def create_draft(base, key, name, request, *, parent=None, capabilities=None, check=""):
    """Start from a working example without claiming its implementation or acceptance."""
    if (not key or not FEATURE_ID.fullmatch(key) or RESERVED_ID.fullmatch(key)
            or not name or not name.strip() or not request or not request.strip()):
        raise ValueError("draft needs --id (lowercase slug), --name and --request")
    catalog = json.loads(CATALOG.read_bytes())
    if any(t["id"] == key for t in catalog["templates"]):
        raise ValueError(f"Feature already registered: {key}")
    selected = base["capabilities"] if capabilities is None else capabilities
    known = {c["id"] for c in catalog["capabilities"]}
    if (not selected or not all(isinstance(c, str) and c in known for c in selected)
            or len(selected) != len(set(selected))):
        raise ValueError("Select one or more unique capabilities from the local catalog")
    for text in (name, request, check):
        text.encode("utf-8")
    folder = (parent if parent is not None else WORK / "feature-drafts") / key
    folder.mkdir(parents=True, exist_ok=False)
    draft = {
        "id": key, "name": name.strip(), "request": request.strip(), "story": "",
        "capabilities": selected, "steps": [], "module": base["module"],
        "existing": "功能草稿。", "next": "", "check": check.strip(),
    }
    write_json(folder / "template.json", draft)
    write_json(folder / "reference.json", base)
    write_json(folder / "idea.json", {"schema": IDEA_SCHEMA, "base": base["id"],
               **{k: draft[k] for k in ("id", "name", "request", "capabilities", "check")}})
    by_id = {c["id"]: c for c in catalog["capabilities"]}
    guide = "\n".join([
        f"# {draft['name']}", "", draft["request"], "",
        "验收动作 · " + (draft["check"] or "结合实际使用场景补齐。"), "",
        *[f"- [{by_id[c]['name']}](../../../../artifacts/esp-design/index.html#capabilities/{c})"
          f" · {by_id[c]['module']} · {by_id[c]['owner']}" for c in selected], "",
        "保留 idea.json 作为最初的想法。登记后重新生成 ESPDesign，在创作工作台打开它，对照样板和新功能。", "",
        "## 开发起点", "",
        "1. 在 template.json 确认能力和归属模块，补全使用场景、操作顺序、当前进度和验收动作。",
        "2. 用 reference.json 查样板的页面、状态和事件。为新行为选择状态所有者，核对存档位置、取消与恢复。",
        "3. 在模块登记表接入实现与专项。在 template.json 补齐 runtime 后，用 register 校验并登记。",
        "4. 运行下面的命令，核对新功能的入口、电脑表现和检查结果。实机体验沿同版记录验收。", "",
        *[f"    python scripts/dev-feature.py {key} {action}" for action in ("register", "show", "preview", "check")],
        "    python scripts/build-esp-design.py", "    node tests/esp-design-browser.cjs", "",
        f"## 参考样板 · {base['name']}", "",
        *["    " + line for line in brief(base).splitlines()], "",
    ])
    (folder / "README.md").write_text(guide, encoding="utf-8")
    return folder
