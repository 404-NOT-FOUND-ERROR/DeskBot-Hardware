"""Build a portable local preview from the active DeskBot expression package."""

import base64
import json
from pathlib import Path
import sys


directory = Path(__file__).resolve().parent
checkout = directory.parents[3]
active = json.loads((checkout / "tmp/expression-projects/active.json").read_bytes())
package = Path(active["package"])
asset = (package / "face-motion.dfm").read_bytes()
if asset[:4] != b"DFM1" or int.from_bytes(asset[6:8], "little") != 360:
    raise SystemExit("The preview requires a 360 × 360 DeskBot DFM1 resource.")

app = (directory / "preview.js").read_text(encoding="utf-8")
app = app.replace("__DFM_BASE64__", base64.b64encode(asset).decode("ascii"))
template = (directory / "preview.html").read_text(encoding="utf-8")
for marker, source in {
    "/* DFM_PLAYER */": (package / "preview.js").read_text(encoding="utf-8"),
    "/* GAZE_MOTION */": (directory / "motion.js").read_text(encoding="utf-8"),
    "/* PREVIEW_APP */": app,
}.items():
    template = template.replace(marker, source)

output = Path(sys.argv[1]) if len(sys.argv) == 2 else checkout / "tmp/deskbot-live-motion-preview.html"
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(template, encoding="utf-8")
print(output)
