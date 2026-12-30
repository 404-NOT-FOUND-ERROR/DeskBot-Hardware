"""Bounded views of complete local development logs."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "tmp/agent-development"
ANSI = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\))")
CAUSES = [
    ("dependency", r"\bRequirement\s+'.+?'\s+was not met\.\s+Installed version:|"
                   r"\bUnexpected esptool for (?:Build|Flash)\b|"
                   r"\bThe following Python requirements are not satisfied:"),
    ("partition", r"^(?!\s*warning:).*\b(?:partitions?(?: \([^)]*\))? (?:is|are) too small for binary|"
                  r"(?:partition|app binary).*does not fit|too large for .*partition|exceeds .*partition)\b"),
    ("compiler", r"^.+?:\d+(?::\d+)?:\s+(?:fatal\s+)?error:\s"),
    ("linker", r"undefined reference to|will not fit in region|region .*overflowed by"),
    ("cmake", r"^CMake Error\b"),
    ("ninja", r"^ninja: (?:fatal:|error:)"),
    ("preflight", r"^Preflight error:"),
    ("prepare", r"^Prepare error:"),
    ("verification", r"^Verification error:"),
]
CAUSES = [(category, re.compile(pattern, re.IGNORECASE)) for category, pattern in CAUSES]
FALLBACKS = [
    ("test", re.compile(r"^(?:FAIL|ERROR):\s")),
    ("python", re.compile(r"^(?:[\w.]*Error|Exception):\s")),
    ("tool", re.compile(r"^\s*(?:fatal|error):\s", re.IGNORECASE)),
]


def new_run(group: str, prefix: str) -> Path:
    folder = WORK / group
    folder.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=prefix + "-", dir=folder))


def clean_log(path: Path) -> str:
    contents = path.read_bytes().decode("utf-8-sig", errors="replace")
    # Windows PowerShell can add a carriage return to native CRLF output.
    return ANSI.sub("", contents).replace("\r\r\n", "\n").replace("\r\n", "\n").replace("\r", "\n")


def write_json(path: Path, value: dict) -> None:
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    pending.replace(path)


def excerpt(lines: list[str], index: int, before: int = 3, after: int = 6) -> dict:
    start = max(0, index - before)
    # Failed compiler invocations may contain a multi-kilobyte command line.
    width = 260
    return {
        "line": index + 1,
        "start": start + 1,
        "lines": [line if len(line) <= width else line[:width - 1] + "…"
                  for line in lines[start:index + after + 1]],
    }


def diagnose(lines: list[str]) -> dict | None:
    for patterns in (CAUSES, FALLBACKS):
        for index, line in enumerate(lines):
            for category, pattern in patterns:
                if pattern.search(line):
                    return {"category": category, **excerpt(lines, index)}
    if lines:
        return {"category": "unclassified", **excerpt(lines, len(lines) - 1, before=5)}
    return None


def print_excerpt(result: dict | None) -> None:
    if result is None:
        return
    if "category" in result:
        print(f"{result['category']} at line {result['line']}")
    for offset, line in enumerate(result["lines"], start=result["start"]):
        print(f"{'>' if offset == result['line'] else ' '} {offset:5} | {line}")
