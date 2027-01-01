#!/usr/bin/env python3
"""Build the Vampire and Cowboy motion contracts and their real C++ previews."""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import base64
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.motion_preview import motion_build_fingerprint

THEMES = ("vampire", "cowboy")


def load_preview_builder():
    path = ROOT / "scripts/build-preview-wasm.py"
    spec = importlib.util.spec_from_file_location("deskbot_preview_builder", path)
    if not spec or not spec.loader:
        raise RuntimeError("cannot load preview builder")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "tmp/round-face-v2")
    parser.add_argument("--regenerate", action="store_true", help="Recreate both contracts from the authored scores.")
    args = parser.parse_args()
    output_dir = args.output_dir.resolve()
    build_motion = ROOT / "scripts/build-procedural-face.py"
    build_theme = ROOT / "scripts/build-expression-theme.py"
    preview = load_preview_builder()
    output_dir.mkdir(parents=True, exist_ok=True)
    summary = {}
    for theme in THEMES:
        source = ROOT / f"assets/procedural-face/themes/{theme}.json"
        if args.regenerate or not source.is_file():
            source.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run([sys.executable, str(build_theme), theme, "--output", str(source)],
                           cwd=ROOT, check=True)
        include_dir = output_dir / f"{theme}-include"
        include_dir.mkdir(parents=True, exist_ok=True)
        header = include_dir / "studio_procedural_motion.h"
        subprocess.run([sys.executable, str(build_motion), "--input", str(source), "--output", str(header)],
                       cwd=ROOT, check=True)
        wasm = output_dir / f"{theme}.wasm"
        result = preview.build(wasm, target="face", motion_header_dir=include_dir)
        fingerprint = motion_build_fingerprint(theme, source, build_motion, header, wasm, result["compiler"])
        result["theme"] = theme
        result["source"] = str(source.relative_to(ROOT)).replace("\\", "/")
        result["header"] = str(header.relative_to(output_dir)).replace("\\", "/")
        result["fingerprint"] = fingerprint
        result["fingerprint_sha256"] = fingerprint["sha256"]
        summary[theme] = result
    (output_dir / "themes-build.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8", newline="\n")
    # Embed the exact binaries for double-click playback, including offline.
    page = ROOT / "artifacts/round-face-v2"
    bundle = {}
    direction = json.loads((page / "direction.json").read_text(encoding="utf-8"))
    for name in THEMES:
        contract = json.loads((ROOT / summary[name]["source"]).read_text(encoding="utf-8"))
        meta = {key:contract[key] for key in ("semanticOrder", "lifecycle", "aliases")}
        meta["clips"] = {key:clip["keys"][-1][0] for key,clip in contract["clips"].items()}
        if direction.keys() != contract["clips"].keys():
            raise ValueError("each performance needs a stage direction")
        meta["notes"] = {key: note[name] for key,note in direction.items()}
        meta["count"] = sum(len(c["keys"]) for c in contract["clips"].values())
        meta["bytes"] = base64.b64encode((output_dir / f"{name}.wasm").read_bytes()).decode("ascii")
        meta["sha256"] = summary[name]["sha256"]
        meta["fingerprint"] = summary[name]["fingerprint_sha256"]
        meta["fingerprint_components"] = summary[name]["fingerprint"]["components"]
        bundle[name] = meta
        print(name, meta["count"], "poses", summary[name]["bytes"], "bytes", meta["sha256"])
    html = (page / "theme-lab.html").read_text(encoding="utf-8")
    html = html.replace('<link rel="stylesheet" href="theme-lab.css">', '<style>' + (page/"theme-lab.css").read_text(encoding="utf-8") + '</style>')
    html = html.replace('<script src="theme-lab.js"></script>', '<script>window.cast=' + json.dumps(bundle,separators=(",",":")) + ';</script><script>' + (page/"theme-lab.js").read_text(encoding="utf-8") + '</script>')
    (page / "characters.html").write_text(html,encoding="utf-8",newline="\n")


if __name__ == "__main__":
    main()
