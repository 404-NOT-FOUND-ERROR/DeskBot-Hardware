#!/usr/bin/env python3
"""Validate the Agent-facing ESPDesign contract and its local references."""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys

from dev_module_checks import module_files


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_HEADINGS = (
    "## 协作与执行",
    "## 能力与功能模板",
    "## 定位模块",
    "## 运行时与状态所有者",
    "## 声明、复用与硬件边界",
    "## 源定义与生成链路",
    "## 复现与低噪构建",
    "## 自动化检查与设备回执",
    "## 安装、设备观察与交付",
    "## 可视化规则",
)


def local_target(target: str, document: Path = ROOT / "ESPDesign.md") -> Path | None:
    if target.startswith(("https://", "http://", "#")):
        return None
    path = target.split("#", 1)[0].split("?", 1)[0]
    return document.parent / path


def main() -> int:
    design_path = ROOT / "ESPDesign.md"
    text = design_path.read_text(encoding="utf-8")
    headings = set(text.splitlines())
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in headings]
    if missing:
        raise SystemExit("ESPDesign.md missing headings: " + ", ".join(missing))

    broken = []
    documents = [ROOT / name for name in (
        "ESPDesign.md", "AGENTS.md", "DEVELOPMENT.md", "docs/agent-environment-review.md",
        ".agents/skills/deskbot-firmware-face/SKILL.md",
    )]
    documents.extend(sorted((ROOT / ".agents/skills/deskbot-firmware-face/references").glob("*.md")))
    for document in documents:
        for target in re.findall(r"\]\(([^)]+)\)", document.read_text(encoding="utf-8")):
            path = local_target(target, document)
            if path is not None and not path.is_file():
                broken.append(str(document.relative_to(ROOT)) + " -> " + target)
    if broken:
        raise SystemExit("ESPDesign.md broken local links: " + ", ".join(broken))
    if "](ESPDesign.md)" not in (ROOT / "AGENTS.md").read_text(encoding="utf-8"):
        raise SystemExit("AGENTS.md must link to ESPDesign.md")

    registry = json.loads((ROOT / "contracts/dev-modules.v1.json").read_text(encoding="utf-8"))
    modules = registry.get("modules", [])
    if not modules:
        raise SystemExit("contracts/dev-modules.v1.json has no modules")
    required = ("id", "name", "build_profile", "sources", "interfaces", "check", "history")
    invalid = [record.get("id", "<unknown>") for record in modules
               if any(not record.get(field) for field in required)]
    if invalid:
        raise SystemExit("modules missing required fields: " + ", ".join(invalid))
    module_ids = [record["id"] for record in modules]
    if len(module_ids) != len(set(module_ids)):
        raise SystemExit("Duplicate module IDs in contracts/dev-modules.v1.json")
    for record in modules:
        try:
            module_files(record)
        except ValueError as error:
            raise SystemExit(f"{record['id']}: {error}") from error
        for path in (*record["history"].values(), *record.get("preview", {}).values()):
            if not (ROOT / path).is_file():
                raise SystemExit(f"{record['id']}: missing reference {path}")
    examples = set()
    for row in text.splitlines():
        if row.startswith("|") and len(columns := row.split("|")) == 5:
            examples.update(re.findall(r"`([a-z][a-z-]+)`", columns[2]))
    unknown = examples.difference(module_ids)
    if unknown:
        raise SystemExit("Unknown example modules: " + ", ".join(sorted(unknown)))

    generated = subprocess.run(
        [sys.executable, "-B", str(ROOT / "scripts/build-esp-design.py"), "--check"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
        check=False, timeout=240,
    )
    if generated.returncode:
        raise SystemExit(generated.stderr.strip() or "ESPDesign guide is stale")

    print(f"ESPDesign valid · {len(REQUIRED_HEADINGS)} contract sections · {len(modules)} registered modules · guide current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
