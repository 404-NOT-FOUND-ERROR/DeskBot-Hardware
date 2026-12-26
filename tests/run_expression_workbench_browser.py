"""Start an isolated expression workbench for the browser regression."""

from hashlib import sha256
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import random
import runpy
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit
from zipfile import ZipFile

from protocol.expression_pipeline import ExpressionProjects
from tests.expression_pipeline_fixture import R8, ROOT, installed_run, sample_gif


def open_browser_server(handler) -> ThreadingHTTPServer:
    # Windows can assign ephemeral ports that Chromium refuses for HTTP.
    for port in random.sample(range(49152, 65536), 8):
        try:
            return ThreadingHTTPServer(("127.0.0.1", port), handler)
        except OSError as error:
            bind_error = error
    raise bind_error


def run(report: Path) -> int:
    production = runpy.run_path(str(ROOT / "scripts/serve-deskbot-shell-workbench.py"))

    class FixtureHandler(production["Handler"]):
        def do_GET(self):
            path = urlsplit(self.path).path
            if path.startswith(("/expressions/", "/api/expressions/", "/layered-face/")):
                return super().do_GET()
            self.send_error(404)

        def do_POST(self):
            path = urlsplit(self.path).path
            if path in {f"/api/expressions/{name}" for name in ("create", "upload", "bind", "build")}:
                return super().do_POST()
            self.send_error(404)

    scratch = ROOT / "tmp"
    scratch.mkdir(exist_ok=True)
    # The native validator opens the DFM with a standard Windows file path.
    with tempfile.TemporaryDirectory(prefix="expr-", dir=scratch) as folder:
        root = Path(folder)
        baseline = root / "r8"
        baseline.mkdir()
        for name in ("index.html", "face-motion.dfm", "assets-8m.bin", "deskbot-roles.json"):
            shutil.copyfile(R8 / name, baseline / name)
        # Match the preview code and color curve of the current r8 pairing.
        shutil.copyfile(ROOT / "scripts/layered-face-preview.js", baseline / "preview.js")
        metadata = json.loads((R8 / "report.json").read_bytes())
        metadata["face_background_curve"] = "rgb-eased"
        (baseline / "report.json").write_text(json.dumps(metadata), encoding="utf-8")
        gif = root / "asymmetric.gif"
        gif.write_bytes(sample_gif())
        browser_report = root / "playback.json"
        archive = root / "deskbot-expression.zip"
        store = ExpressionProjects(root / "projects", baseline, installed_run(root / "installed"))
        with open_browser_server(FixtureHandler) as server:
            server.expression_projects = store
            server.layered_face_path = baseline
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                process = subprocess.run(
                    ["node", str(ROOT / "tests/expression-pipeline-browser.cjs"), "--fixture",
                     f"http://127.0.0.1:{server.server_port}", str(gif), str(browser_report), str(archive)],
                    cwd=ROOT, timeout=180,
                )
            finally:
                server.shutdown()
                thread.join()
                store.close()

        if process.returncode:
            return process.returncode
        result = json.loads(browser_report.read_bytes())
        with ZipFile(archive) as download:
            result["downloaded_dfm_sha256"] = sha256(download.read("face-motion.dfm")).hexdigest()
        if result["dfm_sha256"] != result["downloaded_dfm_sha256"]:
            raise ValueError("The workbench preview and downloaded ZIP contain different DFM bytes")
        report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result))
        return 0


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1]).resolve()))
