"""Public r8 resources, an asymmetric GIF and a simulated App installation."""

import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

from protocol import airboat_role_deployment as paired
from protocol import studio_app_deployment as app
from protocol.wifi_trial_deployment import app_elf
from tests.wifi_deployment_fixture import snapshot

ROOT = Path(__file__).resolve().parents[1]
R8 = ROOT / "artifacts/layered-face-20261124-r8"


def sample_gif():
    frames = [Image.new("RGBA", (80, 40)) for _ in range(2)]
    ImageDraw.Draw(frames[0]).rectangle((0, 0, 25, 39), fill=(255, 40, 60, 255))
    ImageDraw.Draw(frames[1]).rectangle((54, 0, 79, 39), fill=(40, 80, 255, 255))
    stream = io.BytesIO()
    frames[0].save(stream, format="GIF", save_all=True, append_images=frames[1:],
                   duration=[80, 160], disposal=2, loop=0)
    return stream.getvalue()


def installed_run(folder, baseline=R8):
    before, original, candidate = snapshot()
    resources = (baseline / "assets-8m.bin").read_bytes()
    report = json.loads((baseline / "report.json").read_bytes())
    if len(resources) != paired.SIZE or app.sha(resources) != report["image_sha256"]:
        raise ValueError("invalid expression fixture resource image")
    before = before[:paired.START] + resources + before[paired.START + paired.SIZE:]
    plan = app.prepare(before, candidate, "a" * 64, len(original), edition="E3c")
    folder.mkdir()
    app.persist(folder, plan)
    installed = before[:app.START] + plan.candidate + before[app.START + len(plan.candidate):]
    readback = app.compare(plan, installed, plan.candidate)
    readback.update(app_byte_equal=True, app_sha256=app.sha(plan.candidate))
    boot = dict(firmware_matches_candidate=True)
    app.Journal(folder, plan).save("installed", readback=readback, boot=boot)
    (folder / "install-result.json").write_bytes(app.canonical(
        dict(result="candidate_installed", readback=readback, boot=boot)))
    (folder / "wifi-pins.json").write_bytes(app.canonical(
        dict(app_elf_sha256=app_elf(candidate), candidate_sha256=app.sha(candidate))))
    return folder
