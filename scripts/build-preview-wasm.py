#!/usr/bin/env python3
"""Compile shared firmware controllers for offline ESPDesign previews."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
STORE_SOURCE = ROOT / "firmware/body/main/boards/esp_vocat/customer_ui/memo_store.cc"
STUBS = (ROOT / "tests/cpp/memo_stubs", ROOT / "tests/host_stubs")
TARGETS = {
    "memo": (ROOT / "scripts/memo_wasm.cc", STORE_SOURCE),
    "tools": (ROOT / "scripts/tools_wasm.cc",),
    "face": (ROOT / "scripts/face_wasm.cc",),
}
OUTPUT_DIR = ROOT / "tmp/agent-development/preview-wasm"
WASM_SIGNATURE = b"\x00asm"


def compiler_path(override: str | None = None) -> Path:
    configured = override or os.environ.get("DESKBOT_ZIG")
    if configured:
        path = Path(configured).expanduser()
        if path.is_file():
            return path.resolve()
        if resolved := shutil.which(configured):
            return Path(resolved).resolve()
        raise ValueError(f"Zig compiler does not exist: {configured}")
    installed = importlib.util.find_spec("ziglang")
    if installed and installed.origin:
        binary = Path(installed.origin).parent / ("zig.exe" if os.name == "nt" else "zig")
        if binary.is_file():
            return binary
    candidates = (
        ROOT.parent.parent / "tmp/zig-x86_64-windows-0.15.2/zig.exe",
        ROOT.parent.parent / "tmp/zig-x86_64-linux-0.15.2/zig",
        ROOT.parent.parent / "tmp/zig-aarch64-linux-0.15.2/zig",
    )
    for path in candidates:
        if path.is_file():
            return path.resolve()
    if found := shutil.which("zig"):
        return Path(found).resolve()
    raise ValueError("Install ziglang==0.15.2, add zig to PATH, or set DESKBOT_ZIG.")


def command_for(compiler: Path, output: Path, target: str,
                motion_header_dir: Path | None = None) -> list[str]:
    include_paths = ((motion_header_dir,) if motion_header_dir else ()) + \
        (STUBS if target == "memo" else ()) + (STORE_SOURCE.parent,)
    include_args = [part for path in include_paths for part in ("-I", str(path))]
    if target == "face":
        include_args.extend(["-I", str(STORE_SOURCE.parent.parent), "-DDESKBOT_FACE_RASTER=1"])
        if motion_header_dir:
            header = motion_header_dir / "studio_procedural_motion.h"
            if not header.is_file():
                raise ValueError(f"Generated motion header is missing: {header}")
            if "#define DESKBOT_IS_VAMPIRE " in header.read_text(encoding="utf-8"):
                include_args.append("-DDESKBOT_CHARACTER=1")
    return [
        str(compiler), "c++", "-target", "wasm32-wasi", "-mexec-model=reactor",
        "-std=c++17", "-fno-exceptions", "-fno-rtti", "-Wall", "-Wextra", "-Werror",
        "-Oz", "-s", *include_args, *map(str, TARGETS[target]), "-o", str(output),
    ]


def build(output: Path, *, target: str = "memo", zig: str | None = None,
          motion_header_dir: Path | None = None) -> dict[str, str | int]:
    compiler = compiler_path(zig)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    process = subprocess.run(command_for(compiler, output, target, motion_header_dir), cwd=ROOT, text=True,
                             encoding="utf-8", errors="replace", capture_output=True, timeout=180)
    if process.returncode:
        output.unlink(missing_ok=True)
        raise ValueError((process.stderr + process.stdout).strip() or f"{target} WebAssembly build failed.")
    data = output.read_bytes()
    if not data.startswith(WASM_SIGNATURE):
        output.unlink(missing_ok=True)
        raise ValueError("Zig returned a file without the WebAssembly signature.")
    return {
        "compiler": str(compiler),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "output": str(output),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=TARGETS, default="memo")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--zig", help="Zig 0.15.2 executable. Defaults to DESKBOT_ZIG or the project toolchain.")
    parser.add_argument("--motion-header-dir", type=Path,
                        help="Use a generated studio_procedural_motion.h from this directory for a character preview.")
    args = parser.parse_args()
    try:
        result = build(args.output or OUTPUT_DIR / f"{args.target}.wasm", target=args.target, zig=args.zig,
                       motion_header_dir=args.motion_header_dir)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        print(f"preview-wasm: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
