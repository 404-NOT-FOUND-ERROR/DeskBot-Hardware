"""Package an offline round-screen preview from the validated layout and assets."""

import base64
import json
import runpy
from pathlib import Path
import struct
import tempfile

from firmware.body.scripts.display_menu_layout import (
    CLOCK_ART_SIZE, LAYOUT, MEMO_ART_SIZE, ROUND_TOOL_BACKGROUND_SIZE, load_layout,
    memo_background, round_tool_images, tool_background,
)
from firmware.body.scripts.tool_scenes import compile_scenes
from protocol.eaf_preview import decode_eaf, write_rgba_atlas
from protocol.studio_resource_package import extract_package, load_legacy_tools


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "tmp/agent-development/display-menu-preview/index.html"
SOURCE = ROOT / "firmware/body/main"
ASSET_BYTES = 0x800000


def rgb565a8_pixels(raw, width, height, name):
    pixels = width * height
    if not 0 < pixels or len(raw) != pixels * 3:
        raise ValueError(f"RGB565A8 image size differs from the descriptor in {name}")

    # RGB565A8 stores little-endian color pixels followed by a separate alpha plane.
    colors = struct.iter_unpack("<H", raw[:pixels * 2])
    rgba = bytearray()
    for (color,), alpha in zip(colors, raw[pixels * 2:]):
        red, green, blue = (color >> 11) & 31, (color >> 5) & 63, color & 31
        rgba.extend(((red << 3) | (red >> 2), (green << 2) | (green >> 4),
                     (blue << 3) | (blue >> 2), alpha))
    return bytes(rgba)


def encode_file(path):
    return base64.b64encode(path.read_bytes()).decode("ascii")


def controller_wasm(folder, target, motion_header_dir=None):
    """Keep independent lifetimes for memo reboot and the other controllers."""
    output = folder / f"{target}.wasm"
    builder = runpy.run_path(str(ROOT / "scripts/build-preview-wasm.py"))
    builder["build"](output, target=target, motion_header_dir=motion_header_dir)
    return encode_file(output)


def image_png(path, width, height, rgba):
    write_rgba_atlas(path, (rgba,), width, height)
    return encode_file(path)


def read_home_resources(bindings):
    path = ROOT / bindings["resource_image"]
    parser, _ = load_legacy_tools()
    package = parser.parse_package_bytes(extract_package(path.read_bytes(), ASSET_BYTES), modern=False)
    members = package["members"]
    member = bindings["layout_member"]
    if member not in members:
        raise ValueError(f"GFX layout member {member} is missing from {path.name}")
    index = json.loads(members[member])
    objects = {item["name"]: item for item in index["layout"]}
    icons = {item["file"] for item in index["icon_collection"]}
    if len(objects) != len(index["layout"]):
        raise ValueError("duplicated GFX object name in resource index")

    status = bindings["status_bar"]
    required = {
        status["status_object"]: "image", status["charge_object"]: "image",
        status["battery_object"]: "label", status["clock_object"]: "label",
        status["clock_timer"]: "timer", bindings["listening"]["object"]: "anim",
    }
    for mode in ("caption", "notification", "wifi_setup"):
        required[bindings[mode]["object"]] = "label"
    for name, kind in required.items():
        obj = objects.get(name, {})
        if obj.get("type") != kind:
            raise ValueError(f"expected {kind} GFX object {name} in {member}")
        if kind != "timer" and obj.get("align") not in ("GFX_ALIGN_TOP_MID", "GFX_ALIGN_CENTER"):
            raise ValueError(f"unsupported GFX alignment for {name}")
    assets = {status["battery_asset"], status["charge_asset"], bindings["listening"]["asset"]}
    assets.update(bindings[mode]["status_asset"] for mode in ("listening", "caption", "notification"))
    if assets - (icons & members.keys()):
        raise ValueError(f"GFX icon resources missing from {member}: {sorted(assets - (icons & members.keys()))}")
    if index["text_font"] != bindings["caption"]["font_asset"] or index["text_font"] not in members:
        raise ValueError("GFX caption font differs from the resource index")
    if "face-motion.dfm" not in members:
        raise ValueError("layered face is missing from the resource image")
    return {name: objects[name] for name in required}, assets, members


def prepare_home_assets(bindings, folder):
    objects, icons, members = read_home_resources(bindings)
    listen = bindings["listening"]
    clip = decode_eaf(members[listen["asset"]], fps=listen["fps"])
    frames = []
    for frame in clip.frames:
        # The layered runtime blends this white-on-black mask over the current face.
        rgba = bytearray(b"\xff" * len(frame))
        rgba[3::4] = frame[1::4]
        frames.append(bytes(rgba))
    atlas = folder / "listen.png"
    metadata = write_rgba_atlas(atlas, tuple(frames), clip.width, clip.height)

    images = {}
    for name in sorted(icons - {listen["asset"]}):
        raw = members[name]
        if len(raw) < 12:
            raise ValueError(f"truncated GFX image header in {name}")
        magic, color, _, width, height, stride, _ = struct.unpack_from("<BB5H", raw)
        if magic != 0x19 or color != 0x0A or stride != width * 3:
            raise ValueError(f"expected a GFX RGB565A8 image in {name}")
        pixels = rgb565a8_pixels(raw[12:], width, height, name)
        images[name] = image_png(folder / f"{name}.png", width, height, pixels)
    return {
        "objects": objects, "images": images,
        "listen": {"image": encode_file(atlas), **metadata},
        "face": base64.b64encode(members["face-motion.dfm"]).decode("ascii"),
    }


def preview_html(layout_path=LAYOUT, *, start_page="DUMMY", embedded=False, tools_wasm=None):
    """Embedded tools share the controls and renderer, without loading the home face package."""
    layout = load_layout(layout_path)
    with tempfile.TemporaryDirectory(prefix="display-menu-") as folder:
        folder = Path(folder)
        theme = layout["tool_ui"]
        clock_size = CLOCK_ART_SIZE
        clock_backgrounds = {}
        for name in ("timer", "alarm"):
            pixels = tool_background(theme["surface"], theme["clock"][name], clock_size)
            rgba = rgb565a8_pixels(pixels + b"\xff" * clock_size**2, clock_size, clock_size, name)
            clock_backgrounds[name] = image_png(folder / f"clock-{name}.png", clock_size, clock_size, rgba)
        round_art = round_tool_images()
        size = ROUND_TOOL_BACKGROUND_SIZE
        for name, key in (("WoodfishBackground", "woodfish"), ("ShellBackground", "shell_face")):
            pixels = tool_background(theme["surface"], theme[key], size)
            round_art[name] = (size, size, pixels + b"\xff" * size**2)
        menu_images = {
            name: image_png(folder / f"{name}.png", width, height, rgb565a8_pixels(pixels, width, height, name))
            for name, (width, height, pixels) in round_art.items()
        }
        catalog_path = (ROOT / layout["home_overlays"]["resource_image"]).with_name("deskbot-roles.json")
        role_id = json.loads(catalog_path.read_bytes()).get("default_role_id") if catalog_path.is_file() else None
        data = {
            "layout": {**layout, "compiled_scenes": compile_scenes(layout)},
            "clock_backgrounds": clock_backgrounds,
            "memo_background": image_png(
                folder / "memo-background.png", MEMO_ART_SIZE, MEMO_ART_SIZE,
                rgb565a8_pixels(memo_background(layout["tool_ui"]) + b"\xff" * MEMO_ART_SIZE**2,
                                MEMO_ART_SIZE, MEMO_ART_SIZE, "memo background"),
            ),
            "role_id": role_id,
            "start_page": start_page,
            "memo_wasm": controller_wasm(folder, "memo"),
            "tools_wasm": tools_wasm or controller_wasm(folder, "tools"),
            "sound": encode_file(SOURCE / "assets/common/muyu.ogg"),
            "menu_images": menu_images,
            "home_assets": None if embedded else prepare_home_assets(layout["home_overlays"], folder),
        }
        template = (ROOT / "scripts/display-menu-preview.html").read_text(encoding="utf-8")
        scene_data = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
        html = template
        for token, script in (
            ("__FACE_RENDERER__", "layered-face-preview.js"),
            ("__CLOCK_PREVIEW__", "display-menu-clock-preview.js"),
            ("__MEMO_PREVIEW__", "display-menu-memo-preview.js"),
            ("__HOME_PREVIEW__", "display-menu-home-preview.js"),
            ("__SCENE_INTERACTIONS__", "display-menu-preview.js"),
        ):
            omit = embedded and token in {"__FACE_RENDERER__", "__HOME_PREVIEW__"}
            html = html.replace(token, "" if omit else (ROOT / "scripts" / script).read_text(encoding="utf-8"))
        return html.replace("__SCENE_DATA__", scene_data)


def build_preview(output=DEFAULT_OUTPUT, layout_path=LAYOUT, *, start_page="DUMMY"):
    html = preview_html(layout_path, start_page=start_page)
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="display-menu-", dir=output.parent) as folder:
        pending = Path(folder) / "index.html"
        pending.write_text(html, encoding="utf-8")
        pending.replace(output)
    return output
