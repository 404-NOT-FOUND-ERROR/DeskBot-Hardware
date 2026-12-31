"""Compile both generated firmware pose tables and replay the LCD pixel tests."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BOARD = ROOT / "firmware/body/main/boards/esp_vocat"
spec = importlib.util.spec_from_file_location("compiler", ROOT / "scripts/build-preview-wasm.py")
compiler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compiler)
zig = compiler.compiler_path(None)
for name in ("cowboy", "vampire"):
    out = ROOT / "tmp/native" / name
    out.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, "scripts/build-procedural-face.py",
                    "--input", f"assets/procedural-face/themes/{name}.json",
                    "--output", out / "studio_procedural_motion.h"], cwd=ROOT, check=True)
    unit = out / "test.cc"
    unit.write_text('#include "studio_procedural_face.h"\n#include <cstring>\n'
                    '#include "studio_procedural_motion.h"\n#include "procedural_face_test.cc"\n',
                    encoding="utf-8")
    exe = out / ("check.exe" if sys.platform == "win32" else "check")
    subprocess.run([zig, "c++", "-std=c++17", "-O2", "-UNDEBUG", "-Wall", "-Wextra", "-Werror",
                    "-DDESKBOT_FACE_RASTER=1", "-I", out, "-I", BOARD, "-I", ROOT / "tests/cpp",
                    unit, "-o", exe], cwd=ROOT, check=True)
    result = json.loads(subprocess.check_output([exe], cwd=out, text=True))
    print(name, result)
