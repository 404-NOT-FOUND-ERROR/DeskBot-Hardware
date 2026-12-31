"""Read-only impact plans for the CLI and the offline ESPDesign guide."""

from collections import defaultdict, deque
import json
from pathlib import PurePosixPath
import posixpath
import re
import subprocess

from scripts.build_log import ROOT
from scripts.dev_features import CATALOG, feature_roles
from scripts.dev_module_checks import REGISTRY, load_modules, module_inputs


def changed_paths(base="HEAD", root=ROOT):
    """Compare the worktree (index included) to a commit, keeping both sides of renames."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True).stdout

    try:
        revision = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}").strip().decode("ascii")
    except subprocess.CalledProcessError as error:
        raise ValueError(f"找不到 Git 提交 {base!r}") from error
    tracked = git("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", revision, "--")
    extra = git("ls-files", "--others", "--exclude-standard", "-z")
    return sorted({path.decode("utf-8") for path in (tracked + extra).split(b"\0") if path})


_INCLUDE = re.compile(r'^\s*#\s*include\s*"([^"\n]+)"')
_COMMENTS = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', re.S)


def host_commands(tests):
    """Use the registered test runners. Changed path names never become commands."""
    python, commands = [], []
    for path in dict.fromkeys(tests):
        if re.fullmatch(r"tests/test_\w+\.py", path):
            python.append(path[:-3].replace("/", "."))
        elif re.fullmatch(r"tests/[\w-]+\.cjs", path):
            commands.append("node " + path)
        elif re.fullmatch(r"scripts/(build|check)-[\w-]+\.py", path):
            commands.append("python " + path + (" --check" if path.startswith("scripts/build-") else ""))
        else:
            raise ValueError(f"未知电脑检查入口 {path}")
    if python:
        commands.insert(0, "python -m unittest " + " ".join(python))
    return commands


def reverse_includes(root, sources):
    """Index literal local includes. A line is evidence of a reference, not a build result."""
    paths = {p for p in sources if PurePosixPath(p).suffix in
             {".h", ".hpp", ".c", ".cpp", ".cc", ".inc", ".cxx"} and not p.startswith("tests/")}
    by_name = defaultdict(list)
    for path in sorted(paths):
        by_name[posixpath.basename(path)].append(path)
    reverse = defaultdict(list)
    for path in sorted(paths):
        source = root / path
        if not source.is_file():
            continue
        text = source.read_text(encoding="utf-8-sig")
        text = _COMMENTS.sub(lambda m: m[0] if m[0].startswith('"') else " " + "\n" * m[0].count("\n"), text)
        for number, line in enumerate(text.splitlines(), 1):
            match = _INCLUDE.match(line)
            if not match:
                continue
            name = posixpath.normpath(match[1].replace("\\", "/"))
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
            if target not in paths:
                if target.startswith(("../", "/")) or ":" in target or (root / target).is_file():
                    continue
                candidates = [p for p in by_name[posixpath.basename(name)]
                              if p == name or p.endswith("/" + name)]
                if len(candidates) != 1:
                    continue
                target = candidates[0]
            reverse[target].append((path, number))
    return reverse


class ImpactIndex:
    """Compile the registry, trace steps and feature declarations once per source snapshot."""

    def __init__(self, modules=None, catalog=None, root=ROOT):
        self.modules = modules if modules is not None else load_modules()
        catalog = catalog if catalog is not None else json.loads(CATALOG.read_bytes())
        self.capabilities = {item["id"]: item for item in catalog["capabilities"]}
        self.templates = {item["id"]: item for item in catalog["templates"]}
        self.roles = defaultdict(dict)
        self.scenarios = {}
        self.cap_files = {}
        self.feature_files = {}
        self.owners = defaultdict(set)
        registry = root / REGISTRY.relative_to(ROOT)
        self.host = json.loads(registry.read_bytes()).get("host_checks", {}) if registry.is_file() else {}
        self.products = set()
        for key, entry in self.host.items():
            if key in self.modules or not entry["tests"]:
                raise ValueError(f"电脑检查重名或缺少测试 {key}")
            self.products.update(entry.get("outputs", []))
            for role in ("inputs", "tests", "outputs"):
                for path in entry.get(role, []):
                    self.roles[path].setdefault(key, []).append(f"host_checks.{role}")
        for key, module in self.modules.items():
            for role, path in module_inputs(module):
                roles = self.roles[path].setdefault(key, [])
                if role not in roles:
                    roles.append(role)
                if role.startswith(("sources.", "interfaces.")) and not path.startswith("tests/"):
                    self.owners[path].add(key)
            for name, definition in module.get("scenarios", {}).items():
                keys = [step["source"] for step in definition.get("trace_steps", [])]
                keys.extend(definition.get("impact_sources", []))
                if not keys or name in self.scenarios:
                    raise ValueError(f"场景来源缺失或重名 {name}")
                self.scenarios[name] = (key, self._files(key, keys), definition)
        for key, item in self.capabilities.items():
            self.cap_files[key] = list(dict.fromkeys(self.modules[item["module"]]["sources"][role]
                                                    for role in item["sources"]))
        for key, item in self.templates.items():
            if spec := item.get("runtime"):
                self.feature_files[key] = self._files(item["module"], feature_roles(spec))
        for item in [*self.templates.values(), *(s[2] for s in self.scenarios.values())]:
            unknown = set(item.get("capabilities", [])) - self.capabilities.keys()
            if unknown:
                raise ValueError(f"未登记的能力 {sorted(unknown)}")
        for path in self.roles:
            file = PurePosixPath(path)
            if file.is_absolute() or ".." in file.parts or "\\" in path or ":" in path:
                raise ValueError(f"仓库路径无效 {path}")
        self.missing = {p for p in self.roles if not (root / p).is_file()}
        self.reverse = reverse_includes(root, self.owners)

    def _files(self, module_id, keys):
        module = self.modules[module_id]
        files = {**module["interfaces"], **module["sources"]}
        return {files[key] for key in keys}

    def resolve(self, value):
        path = posixpath.normpath(value.replace("\\", "/"))
        if not value.strip() or path in (".", "..") or path.startswith(("/", "../")) or ":" in path:
            raise ValueError("请输入仓库相对路径或已登记的文件名")
        if "/" not in path and path not in self.roles:
            matches = sorted(p for p in self.roles if posixpath.basename(p) == path)
            if len(matches) > 1:
                raise ValueError("同名文件，请指定路径 " + "、".join(matches))
            if matches:
                return matches[0]
        return path

    def for_capability(self, key):
        if key not in self.cap_files:
            raise ValueError(f"未知能力 {key!r}，可选 " + "、".join(self.cap_files))
        return self.analyze(self.cap_files[key])

    def analyze(self, paths):
        paths = list(dict.fromkeys(paths))
        selected = [p for p in paths if p in self.roles]
        # One shortest explanation per consumer. A shared file never fans out via other templates.
        visited = set(selected)
        queue = deque(selected)
        edges = []
        while queue:
            target = queue.popleft()
            for path, line in self.reverse.get(target, []):
                if path in visited:
                    continue
                visited.add(path)
                queue.append(path)
                edges.append({"includes": target, "path": path, "line": line})

        direct = {m for p in selected for m in self.owners.get(p, ())}
        consumers = {m for p in visited for m in self.owners.get(p, ())} - direct
        registered = {m for p in selected for m in self.roles[p]}
        supporting = registered - direct - consumers - self.host.keys()
        host = {k: item for k, item in self.host.items() if k in registered}
        inputs = set(selected)
        caps = {k for k, files in self.cap_files.items() if not inputs.isdisjoint(files)}
        # Host simulators can include many unrelated pages. Keep their references without
        # attributing the entire simulator to a firmware change.
        relevant = inputs | {p for p in visited if p.startswith("firmware/")}
        consumers_by_cap = {k: sorted(relevant.intersection(files)) for k, files in self.cap_files.items()
                            if k not in caps and not relevant.isdisjoint(files)}
        scenarios, related, linked = [], set(), set()
        for name, (module, files, definition) in self.scenarios.items():
            if found := files & relevant:
                scenarios.append({"id": name, "module": module, "files": sorted(found),
                                  "title": definition["title"], "expectations": definition["expectations"]})
                related.update(definition.get("capabilities", []))
                linked.add(module)
        related -= caps | consumers_by_cap.keys()
        templates = []
        for key, item in self.templates.items():
            via = [k for k in item["capabilities"] if k in caps]
            files = sorted(relevant & self.feature_files.get(key, set()))
            if via or files:
                templates.append({"id": key, "via": via, "files": files, "name": item["name"],
                                  "check": item["check"], "runnable": key in self.feature_files})
                if files:
                    linked.add(item["module"])
        linked.update(self.capabilities[k]["module"] for k in related)
        linked -= direct | consumers | supporting
        groups = {"direct": sorted(direct), "consumers": sorted(consumers),
                  "supporting": sorted(supporting), "linked": sorted(linked)}
        browser = {m for p in selected for m, roles in self.roles[p].items()
                   if any(r.startswith(("preview.", "browser_check")) for r in roles)}
        checks = host_commands(test for item in host.values() for test in item["tests"])
        for group in groups.values():
            for m in group:
                module = self.modules[m]
                extra = " --browser" if m in browser and module.get("browser_check") else ""
                checks.append(f"python scripts/dev-module.py {m} check{extra}")
                if m == "display-menu" and m in browser:
                    checks.extend(["python scripts/dev-module.py display-menu preview --firmware",
                                   "node " + module["preview"]["browser_check"]])
        return {
            "schema": "deskbot.impact/v1",
            "registrations": {p: self.roles[p] for p in selected},
            "unmapped": [p for p in paths if p not in self.roles],
            "missing": sorted(visited & self.missing),
            "references": edges, "modules": groups,
            "host_checks": [{"id": key, "name": item["name"], "expectation": item["expectation"]}
                            for key, item in host.items()],
            "capabilities": sorted(caps), "via_includes": consumers_by_cap, "related": sorted(related),
            "scenarios": scenarios, "templates": templates, "commands": checks,
        }

    def guide(self):
        # A page can be regenerated from a checkout without generated products.
        def snapshot(path):
            plan = self.analyze([path])
            if path in self.products:
                plan["missing"] = []
            return plan

        return {"files": {p: snapshot(p) for p in sorted(self.roles)},
                "capabilities": {k: self.for_capability(k) for k in self.cap_files}}

    def describe(self, plan):
        lines = list(plan["registrations"])
        for key, label in (("direct", "实现与接口"), ("consumers", "引用方"),
                           ("supporting", "检查与预览"), ("linked", "联测模块")):
            if plan["modules"][key]:
                lines.append(label + "  " + "、".join(plan["modules"][key]))
        for key, label in [("unmapped", "待追查"), ("missing", "登记文件已移除")]:
            lines.extend(f"{label}  {p}" for p in plan[key])
        lines.extend(f"电脑检查  {h['name']} · {h['expectation']}" for h in plan["host_checks"])
        for edge in plan["references"]:
            lines.append(f"引用  {edge['includes']} ← {edge['path']}:{edge['line']}")
        for key, label in [("capabilities", "直接能力"), ("via_includes", "引用方能力"), ("related", "场景联测")]:
            if plan[key]:
                lines.append(label + "  " + "、".join(self.capabilities[c]["name"] for c in plan[key]))
        for scene in plan["scenarios"]:
            lines.append(f"复测  {scene['title']} · " + " ".join(scene["expectations"]))
        for item in plan["templates"]:
            kind = "功能样板" if item["runnable"] else "组合建议"
            lines.append(f"{kind}  {item['name']} · {item['check']}")
        if plan["commands"]:
            lines.extend(["建议运行", *plan["commands"]])
        return "\n".join(lines) or "工作树与基准一致。"
