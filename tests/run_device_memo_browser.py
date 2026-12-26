"""Build a standalone preview and exercise the memo scene in Chromium."""

from pathlib import Path
import os
import shutil
import subprocess
import sys

from scripts.display_menu_preview import ROOT, build_preview


def run(report: Path) -> int:
    preview = build_preview(report.with_name("index.html"))
    process = subprocess.run(
        ["node", str(ROOT / "tests/display-menu-layout-browser.cjs"), str(preview), "--memo-only"],
        cwd=ROOT, env={**os.environ, "DESKBOT_PYTHON": sys.executable}, timeout=180,
    )
    if process.returncode == 0:
        generated = preview.with_name("browser-results.json")
        if generated != report:
            shutil.copyfile(generated, report)
    return process.returncode


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1]).resolve()))
