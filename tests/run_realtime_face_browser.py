"""Run the production-player ESPDesign regression in the configured browser."""

import json
from pathlib import Path
import shutil
import subprocess
import sys

from tests.test_layered_runtime import ROOT


def run(report: Path) -> int:
    node = shutil.which("node")
    result = {"result": "failed", "test": "realtime-face-browser"}
    if not node:
        result["error"] = "Node.js was not found in PATH."
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        return 1
    result["checks"] = []
    for name in ("round-face-speech-browser.cjs", "esp-design-face-browser.cjs"):
        process = subprocess.run([node, str(ROOT / "tests" / name)], cwd=ROOT,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=240)
        result["checks"].append({"name": name, "exit_code": process.returncode,
                                 "summary": (process.stdout or process.stderr).strip()[-2000:]})
        if process.returncode:
            break
    result["result"] = "passed" if len(result["checks"]) == 2 and all(x["exit_code"] == 0 for x in result["checks"]) else "failed"
    result["summary"] = "\n".join(check["summary"] for check in result["checks"])
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(result["summary"])
    return 0 if result["result"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1]).resolve()))
