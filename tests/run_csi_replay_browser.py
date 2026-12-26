"""Serve the production replay route for its isolated browser check."""

from http.server import ThreadingHTTPServer
from pathlib import Path
import runpy
import subprocess
import sys
import threading

from scripts.build_log import ROOT


def run(report):
    production = runpy.run_path(str(ROOT / "scripts/serve-deskbot-shell-workbench.py"))

    class ReplayHandler(production["Handler"]):
        def do_GET(self):
            if self.path.startswith("/sensors/csi/"):
                return super().do_GET()
            self.send_error(404)

        def do_POST(self):
            self.send_error(405)

    with ThreadingHTTPServer(("127.0.0.1", 0), ReplayHandler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            return subprocess.run(
                ["node", str(ROOT / "tests/csi-replay-browser.cjs"),
                 f"http://127.0.0.1:{server.server_port}", str(report)],
                cwd=ROOT, timeout=90,
            ).returncode
        finally:
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1]).resolve()))
