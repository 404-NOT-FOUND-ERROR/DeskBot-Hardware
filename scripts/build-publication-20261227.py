#!/usr/bin/env python3
"""Record the current source line while keeping earlier release evidence immutable."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.publication_evidence import SourceReview, source_pairs, git_text_attributes, source_sha256

CURRENT = "artifacts/publication-20261227/source-snapshot.json"
REVIEW = "artifacts/publication-20261227/source-review.json"
PREVIOUS_SCRIPT = ROOT / "scripts/build-publication-20261129.py"
spec = importlib.util.spec_from_file_location("publication_november_29", PREVIOUS_SCRIPT)
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)

REPORTS = [*previous.REPORTS, previous.CURRENT]
ARCHIVES = sorted(set((*previous.ARCHIVES, previous.CURRENT,
    "artifacts/publication-20261129/source-review.json",
    "artifacts/publication-20261129/regeneration.json",
    "artifacts/publication-20261129/review.md",
    "artifacts/publication-20261129/verification.json")))


def reason_for(path: str) -> str:
    """Describe why this source belongs to the current mainline review."""
    if path.startswith("firmware/"):
        return "12 月主线持续整合实时表情、显示、语音和底座行为；本记录更新来源核对点，旧版回执按原文保留。"
    if path.startswith("protocol/client_head_touch") or path.startswith("scripts/sync-head-touch"):
        return "12 月交互追踪加入摸头事件与客户端回执关联；本记录对应当前实现，历史事件报告保持不变。"
    if path.startswith(("protocol/", "gateway/", "contracts/")):
        return "12 月主线完善设备协议与任务交接；本记录连接当前接口来源，历史构建与现场证据保持原样。"
    if path.startswith(("tests/", ".github/")):
        return "当前回归与 CI 随主线实现更新；旧报告仍保留当时测试输入和结果。"
    if path.startswith(("docs/", "README", "CHANGELOG", "ESPDesign.md", "DEVELOPMENT.md")):
        return "主线说明已按当前能力与 Agent 工作流更新；归档报告仍指向原版本来源。"
    if path.startswith(("artifacts/", "assets/")):
        return "当前可视化与资源记录随已完成能力演进；此处只登记来源变化，不改写历史验收内容。"
    if path.startswith(("scripts/", "tools/")):
        return "当前开发工具链随模块和构建流程演进；本记录标明可复核的当前脚本来源。"
    return "该文件属于当前 DeskBot 主线输入；新来源记录标明版本变化，历史记录继续保持原样。"


def products() -> dict[str, bytes]:
    names = set(filter(None, subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], cwd=ROOT,
    ).decode("utf-8").split("\0")))
    sources = names - {CURRENT, REVIEW}
    text_attributes = git_text_attributes(ROOT, sources | set(ARCHIVES))
    digests = {name: source_sha256(ROOT, name, text_attributes) for name in sorted(sources)}
    reports = []
    for relative in REPORTS:
        raw = (ROOT / relative).read_bytes()
        changes = []
        for name, before in sorted(source_pairs(json.loads(raw))):
            after = digests.get(name)
            if after is None:
                raise ValueError("historical source missing from current mainline: " + name)
            if before != after:
                changes.append(dict(path=name, before_sha256=before, after_sha256=after,
                    reason=reason_for(name)))
        reports.append(dict(path=relative, sha256=hashlib.sha256(raw).hexdigest(), changes=changes))
    snapshot = dict(schema="deskbot.publication_source_snapshot/v1", edition="PUB-2026-12-27",
        hardware_accessed=False, device_written=False,
        sources=[dict(path=name, sha256=digest) for name, digest in digests.items()],
        historical_files=[dict(path=name, sha256=source_sha256(ROOT, name, text_attributes))
            for name in ARCHIVES])
    review = dict(schema="deskbot.source_review/v1", edition="PUB-2026-12-27",
        historical_reports_rewritten=False, current_report=CURRENT, reports=reports)
    encode = lambda value: (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    return {CURRENT: encode(snapshot), REVIEW: encode(review)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for relative, raw in products().items():
        path = ROOT / relative
        if args.check:
            if not path.is_file() or path.read_bytes() != raw:
                raise ValueError("current source record differs: " + relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
    SourceReview(review=REVIEW)
    print("December 27 source review " + ("checked" if args.check else "recorded"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
