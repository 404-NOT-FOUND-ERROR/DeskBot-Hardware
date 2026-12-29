#!/usr/bin/env python3
"""Publish referenced local run evidence with private device and network identifiers removed."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_DIR = "artifacts/agent-evidence/2026-12-27"
MANIFEST = f"{PUBLIC_DIR}/manifest.json"
README = f"{PUBLIC_DIR}/README.md"
DOCS = [ROOT / "README.md", ROOT / "README.en.md", ROOT / "THIRD_PARTY.md", *sorted((ROOT / "docs").glob("*.md"))]
DEVICE_ID = re.compile(r"(?i)^device-[0-9a-f]{16,}$")
MAC = re.compile(r"(?i)(?<![0-9a-f])(?:[0-9a-f]{2}:){5}[0-9a-f]{2}(?![0-9a-f])")
IPV4 = re.compile(r"(?<![0-9.])(?:\d{1,3}\.){3}\d{1,3}(?![0-9.])")
LOCAL_PATH_MARKER = re.compile(r"(?i)(?:[A-Z]:[\\/].*(?:Codex Project|Users[\\/])|\\\\\?\\[A-Z]:[\\/])")
TOKEN = re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def redact_string(value: str, counts: dict[str, int]) -> str:
    if LOCAL_PATH_MARKER.search(value):
        counts["local_path"] = counts.get("local_path", 0) + 1
        return "<local-path-redacted>"
    if TOKEN.search(value):
        counts["credential"] = counts.get("credential", 0) + 1
        value = TOKEN.sub("<credential-redacted>", value)
    private_network_name = re.compile(r"(?i)Galaxy\s+S24\+?")
    if private_network_name.search(value):
        counts["network_name"] = counts.get("network_name", 0) + 1
        value = private_network_name.sub("<private-network>", value)
    def replace_mac(match):
        counts["network_address"] = counts.get("network_address", 0) + 1
        return "<private-mac>"
    value = MAC.sub(replace_mac, value)
    def replace_ip(match):
        counts["network_address"] = counts.get("network_address", 0) + 1
        return "<private-ip>"
    value = IPV4.sub(replace_ip, value)
    if DEVICE_ID.fullmatch(value):
        counts["device_id"] = counts.get("device_id", 0) + 1
        return "device-redacted"
    return value


def redact_json(value, counts: dict[str, int], key: str = ""):
    normalized = key.casefold()
    if isinstance(value, dict):
        return {name: redact_json(item, counts, str(name)) for name, item in value.items()}
    if isinstance(value, list):
        return [redact_json(item, counts, key) for item in value]
    if isinstance(value, str):
        if normalized in {"device_id", "mac", "bssid"}:
            if value:
                counts["device_id" if normalized == "device_id" else "network_address"] = counts.get(
                    "device_id" if normalized == "device_id" else "network_address", 0) + 1
            return "device-redacted" if normalized == "device_id" else "<private-mac>"
        if normalized in {"ssid", "wifi_ssid", "network_name"}:
            if value:
                counts["network_name"] = counts.get("network_name", 0) + 1
            return "<private-network>"
        if normalized in {"password", "token", "credential", "api_key", "secret"}:
            if value:
                counts["credential"] = counts.get("credential", 0) + 1
            return "<credential-redacted>"
        return redact_string(value, counts)
    return value


def sanitize(raw: bytes, suffix: str) -> tuple[bytes, dict[str, int]]:
    counts: dict[str, int] = {}
    if suffix.casefold() == ".json":
        document = json.loads(raw.decode("utf-8-sig"))
        rendered = json.dumps(redact_json(document, counts), ensure_ascii=False, indent=2) + "\n"
        return rendered.encode("utf-8"), counts
    text = raw.decode("utf-8", errors="replace")
    output = []
    for line in text.splitlines(keepends=True):
        if LOCAL_PATH_MARKER.search(line):
            counts["local_path_line"] = counts.get("local_path_line", 0) + 1
            ending = "\n" if line.endswith("\n") else ""
            output.append("<local-path-log-line-redacted>" + ending)
            continue
        for pattern in (r"(?i)(Found AP:\s*)[^,\r\n]+", r"(?i)(connected with\s+)[^,\r\n]+"):
            matches = len(re.findall(pattern, line))
            if matches:
                counts["network_name"] = counts.get("network_name", 0) + matches
                line = re.sub(pattern, r"\1<private-network>", line)
        network_name = re.compile(r"(?i)Galaxy\s+S24\+?")
        if network_name.search(line):
            counts["network_name"] = counts.get("network_name", 0) + 1
            line = network_name.sub("<private-network>", line)
        for pattern, category, replacement in ((MAC, "network_address", "<private-mac>"),
                                                (IPV4, "network_address", "<private-ip>"),
                                                (TOKEN, "credential", "<credential-redacted>")):
            def replace(match, category=category, replacement=replacement):
                counts[category] = counts.get(category, 0) + 1
                return replacement
            line = pattern.sub(replace, line)
        line = re.sub(r"(?i)device-[0-9a-f]{16,}", "device-redacted", line)
        if "device-redacted" in line:
            counts["device_id"] = counts.get("device_id", 0) + 1
        ending = "\r\n" if line.endswith("\r\n") else "\n" if line.endswith(("\n", "\r")) else ""
        body = line[:-len(ending)] if ending else line
        trimmed = body.rstrip(" \t")
        if trimmed != body:
            counts["trailing_whitespace"] = counts.get("trailing_whitespace", 0) + 1
        line = trimmed + ending
        output.append(line)
    return "".join(output).encode("utf-8"), counts


def link_parts(target: str) -> tuple[str, str]:
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1]
    path, marker, fragment = target.partition("#")
    return unquote(path), (marker + fragment) if marker else ""


def collect_linked_sources() -> dict[str, str]:
    found: dict[str, str] = {}
    link_re = re.compile(r"(!?\[[^\]]*\]\()([^)\s]+)(\))")
    for doc in DOCS:
        content = doc.read_text(encoding="utf-8")
        for match in link_re.finditer(content):
            path, _fragment = link_parts(match.group(2))
            if not path or re.match(r"(?:[a-z]+:|#)", path, re.I):
                continue
            resolved = (doc.parent / path).resolve()
            try:
                relative = resolved.relative_to(ROOT).as_posix()
            except ValueError:
                continue
            if relative.startswith("tmp/") and resolved.is_file():
                found[relative] = f"{PUBLIC_DIR}/{relative.removeprefix('tmp/')}"
    return found


def load_manifest() -> dict:
    data = json.loads((ROOT / MANIFEST).read_text(encoding="utf-8"))
    if data.get("schema") != "deskbot.local_evidence_bundle/v1":
        raise ValueError("unsupported evidence bundle manifest")
    entries = data.get("items")
    if not isinstance(entries, list):
        raise ValueError("evidence bundle items are missing")
    return data


def readme_text() -> str:
    return (
        "# DeskBot 开发回执索引\n\n"
        "这里收拢开发手册所引用的构建、模块检查、实机观察和工作台运行回执。每项在清单中保留原始来源路径及 SHA-256，并记录公开副本的 SHA-256。\n\n"
        "为便于公开复核，副本已清除设备唯一标识、本机路径、热点名称、BSSID、局域网地址与凭据字段。来源报告里的内嵌摘要仍对应原始采集件，公开副本的完整性以清单中的 `published_sha256` 为准。\n\n"
        "用 `python scripts/publish-local-evidence.py --check` 校验公开副本。只有原工作区仍保留 `tmp/` 来源文件时，才可运行 `--refresh` 重建。\n"
    )


def write_bundle(sources: dict[str, str]) -> dict:
    items = []
    for source, published in sorted(sources.items()):
        source_path = (ROOT / source).resolve()
        published_path = (ROOT / published).resolve()
        if not source_path.is_relative_to(ROOT / "tmp") or not published_path.is_relative_to(ROOT / PUBLIC_DIR):
            raise ValueError("evidence item escapes its allowed root")
        if not source_path.is_file():
            raise FileNotFoundError(source)
        source_raw = source_path.read_bytes()
        clean, redactions = sanitize(source_raw, source_path.suffix)
        published_path.parent.mkdir(parents=True, exist_ok=True)
        published_path.write_bytes(clean)
        items.append(dict(source=source, path=published, source_sha256=digest(source_raw),
                          published_sha256=digest(clean), bytes=len(clean), redactions=redactions))
    manifest = dict(schema="deskbot.local_evidence_bundle/v1", edition="2026-12-27",
                    item_count=len(items), source_privacy="device and local network identifiers redacted",
                    items=items)
    (ROOT / MANIFEST).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (ROOT / README).write_text(readme_text(), encoding="utf-8")
    return manifest


def rewrite_links(sources: dict[str, str]) -> int:
    rewrites = 0
    link_re = re.compile(r"(!?\[[^\]]*\]\()([^)\s]+)(\))")
    for doc in DOCS:
        content = doc.read_text(encoding="utf-8")
        def replace(match):
            nonlocal rewrites
            path, fragment = link_parts(match.group(2))
            if not path or re.match(r"(?:[a-z]+:|#)", path, re.I):
                return match.group(0)
            resolved = (doc.parent / path).resolve()
            try:
                source = resolved.relative_to(ROOT).as_posix()
            except ValueError:
                return match.group(0)
            published = sources.get(source)
            if published is None:
                return match.group(0)
            relative = Path(os.path.relpath(ROOT / published, doc.parent)).as_posix()
            replacement = quote(relative, safe="/._-()") + fragment
            rewrites += 1
            return match.group(1) + replacement + match.group(3)
        updated = link_re.sub(replace, content)
        if updated != content:
            doc.write_text(updated, encoding="utf-8", newline="")
    return rewrites


def check_bundle() -> tuple[int, int]:
    manifest = load_manifest()
    items = manifest["items"]
    if manifest.get("edition") != "2026-12-27" or manifest.get("source_privacy") != \
            "device and local network identifiers redacted":
        raise ValueError("evidence bundle publication contract differs")
    observed = set()
    for item in items:
        published = item.get("path", "")
        path = (ROOT / published).resolve()
        if not path.is_relative_to(ROOT / PUBLIC_DIR) or not path.is_file():
            raise ValueError("missing or out-of-range public evidence: " + str(published))
        if published in observed:
            raise ValueError("duplicate published evidence: " + published)
        observed.add(published)
        raw = path.read_bytes()
        if digest(raw) != item.get("published_sha256") or len(raw) != item.get("bytes"):
            raise ValueError("public evidence digest differs: " + published)
        text = raw.decode("utf-8", errors="replace")
        if TOKEN.search(text) or LOCAL_PATH_MARKER.search(text):
            raise ValueError("private path or credential remains: " + published)
        if MAC.search(text) or IPV4.search(text):
            raise ValueError("private network address remains: " + published)
        if (re.search(r'"(?:mac|device_id)"\s*:\s*"(?:[0-9a-f]{2}:){5}[0-9a-f]{2}"|"device_id"\s*:\s*"device-[0-9a-f]{16,}"', text, re.I)
                or re.search(r"(?i)device-[0-9a-f]{16,}", text)):
            raise ValueError("private device identifier remains: " + published)
    if manifest.get("item_count") != len(items):
        raise ValueError("evidence item count differs")
    readme_path = (ROOT / README).resolve()
    if not readme_path.is_relative_to(ROOT / PUBLIC_DIR) or not readme_path.is_file() \
            or readme_path.read_text(encoding="utf-8") != readme_text():
        raise ValueError("evidence bundle README differs")
    expected_files = observed | {MANIFEST, README}
    actual_files = {path.relative_to(ROOT).as_posix() for path in (ROOT / PUBLIC_DIR).rglob("*") if path.is_file()}
    if actual_files != expected_files:
        raise ValueError("evidence directory membership differs")
    return len(items), sum(int(item.get("bytes", 0)) for item in items)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--import-doc-links", action="store_true", help="archive currently linked tmp evidence and retarget links")
    action.add_argument("--refresh", action="store_true", help="refresh the archive from its recorded local tmp sources")
    action.add_argument("--check", action="store_true", help="verify the published bundle without local sources")
    args = parser.parse_args()
    if args.check:
        count, size = check_bundle()
        print(f"public evidence bundle passed: {count} files, {size} bytes")
        return 0
    if args.import_doc_links:
        sources = collect_linked_sources()
        if not sources:
            raise ValueError("no local tmp evidence links were found")
        manifest = write_bundle(sources)
        rewrites = rewrite_links(sources)
        print(f"archived {manifest['item_count']} evidence files and rewrote {rewrites} document links")
    else:
        manifest = load_manifest()
        sources = {item["source"]: item["path"] for item in manifest["items"]}
        updated = write_bundle(sources)
        print(f"refreshed {updated['item_count']} evidence files from local tmp sources")
    count, size = check_bundle()
    print(f"public evidence bundle passed: {count} files, {size} bytes")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print("evidence bundle error: " + str(error), file=sys.stderr)
        raise SystemExit(1)
