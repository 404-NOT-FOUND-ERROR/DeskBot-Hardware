#!/usr/bin/env python3
"""Validate the DeskBot round-screen layout and generate its firmware header."""

import argparse
import base64
import json
from pathlib import Path
import re
import zlib

if __package__:
    from . import display_scene, tool_scenes
else:
    import display_scene
    import tool_scenes


LAYOUT = Path(__file__).resolve().parents[1] / "main/boards/esp_vocat/display-menu-layout.json"
ROUND_TOOL_ART = LAYOUT.with_name("round-tool-art.json")
HEADER = "deskbot_display_menu_layout.h"
SCHEMA = "deskbot.display_menu_layout/v7"
LEGACY_SHARED_SCHEMA = "deskbot.display_menu_layout/v6"
LEGACY_OBJECT_SCHEMA = "deskbot.display_menu_layout/v5"
LEGACY_MEMO_SCHEMA = "deskbot.display_menu_layout/v4"
LEGACY_OVERLAY_SCHEMA = "deskbot.display_menu_layout/v3"
LEGACY_SCHEMA = "deskbot.display_menu_layout/v1"
LEGACY_TIMER_SCHEMA = "deskbot.display_menu_layout/v2"
OFFSET = (-179, 179)
SIZE = (1, 360)
COLOR = display_scene.COLOR
LABEL_TEXT = re.compile(r"[ -~]{1,32}")
MEMO_LABEL = display_scene.MEMO_LABEL
REGION = {"width": SIZE, "height": SIZE, "offset_x": OFFSET, "offset_y": OFFSET}
CLOCK_THEME = dict.fromkeys(("accent", "edge", "glow"), COLOR)
CLOCK = {
    "title_y": (30, 54), "compact_title_y": (55, 76), "title_icon": (16, 24), "title_gap": (4, 12),
    "readout_y": (90, 110), "readout_height": (76, 80), "field_width": (80, 90), "colon_width": (16, 24),
    "status_y": (177, 188), "mode_y": (194, 208), "action_y": (242, 256),
    "mode_width": (72, 90), "action_width": (96, 110), "switch_width": (90, 100), "touch_size": (48, 52),
    "surface_height": (30, 38), "gap": (6, 10), "drag_step": (8, 16),
    "radius": (156, 168), "ring_inner": (115, 130), "ring_outer": (169, 172),
    "arc_width": (4, 8), "half_angle": (120, 142), "point_radius": (140, 148),
    "focus_minutes": (1, 60), "rest_minutes": (1, 60), "max_minutes": (60, 60),
    "track": COLOR, "ink": COLOR, "timer": CLOCK_THEME, "alarm": CLOCK_THEME,
}
MEMO_FACE = {
    **dict.fromkeys(("edge", "glow", "track"), COLOR),
    "title_y": (30, 54), "title_icon_size": (16, 24), "title_gap": (4, 12),
    "summary_y": (82, 100), "body_px": (12, 18), "caption_px": (10, 14),
    "check_size": (16, 24), "row_inset": (4, 12), "row_gap": (8, 16),
    "empty_inset": (30, 70), "scroll_radius": (156, 170),
    "scroll_half_angle": (24, 44), "scroll_stroke": (2, 8),
    "confirm_gap": (8, 16), "confirm_inset": (6, 14),
}
TOOL_UI = {
    **dict.fromkeys(("surface", "text", "muted", "track", "memo", "timer", "alarm", "fish", "shell"), COLOR),
    "title_y": (20, 78), "memo_top": (100, 124), "memo_width": (180, 236),
    "memo_height": (144, 192), "row_height": (48, 64), "action_y": (226, 263),
    "memo_face": MEMO_FACE,
    "sip": {"tap_slop": (4, 14), "max_cups": (1, 9999)},
    "clock": CLOCK,
    "woodfish": {
        "edge": COLOR, "glow": COLOR, "x": (80, 110), "y": (80, 103),
        "width": (162, 162), "height": (138, 156), "count_y": (245, 255), "caption_y": (290, 305),
        "mallet_x": (81, 95), "mallet_y": (5, 22), "pivot_x": (0, 63), "pivot_y": (0, 61),
        "pulse_y": (170, 196), "press_scale": (220, 256), "strike_ms": (160, 450),
        "tap_slop": (4, 14), "save_ms": (1000, 5000),
    },
    "shell_face": {
        "edge": COLOR, "glow": COLOR, "figure_y": (77, 90), "name_y": (190, 199),
        "intro_y": (216, 230), "action_y": (265, 275), "confidence_y": (72, 88),
        "status_y": (130, 139), "progress_y": (155, 169), "readings_y": (183, 198),
        "axes_y": (210, 225), "details_y": (258, 268), "archive_head_y": (92, 105),
        "archive_values_y": (141, 161), "archive_row_height": (28, 30), "refresh_ms": (400, 1500),
    },
}
MEMO_ART_SIZE = 120
ROUND_TOOL_BACKGROUND_SIZE = 90
ROUND_TOOL_SIZES = {
    "Woodfish": (162, 138), "Mallet": (64, 62), "ShellFigure": (128, 102),
    "WoodfishIcon": (20, 20), "ShellIcon": (20, 20),
}


def tool_background(surface, theme, size):
    """Sample the three gradients in design 2.1 into a small, opaque RGB565 image."""
    def channels(color):
        return [int(color[i:i + 2], 16) for i in (1, 3, 5)]

    def ellipse(x, y, cx, cy, rx, ry, color, under):
        opacity = max(0, 1 - (((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2) ** 0.5)
        return [base + (over - base) * opacity for base, over in zip(under, color)]

    background = channels(surface)
    top, glow, edge = channels("#13151a"), channels(theme["glow"]), channels(theme["edge"])
    # Dither after compositing to keep the dark gradient smooth in RGB565.
    bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    result = bytearray()
    for row in range(size):
        for column in range(size):
            x, y = (column + .5) / size, (row + .5) / size
            color = ellipse(x, y, .38, 0, .65, .31, top, background)
            color = ellipse(x, y, .50, 1.05, .82, .49, glow, color)
            color = ellipse(x, y, .50, 1.12, .70, .48, edge, color)
            threshold = (bayer[row % 4][column % 4] + .5) / 16
            red, green, blue = (
                min(level, int(value * level / 255 + threshold))
                for value, level in zip(color, (31, 63, 31))
            )
            result.extend(((red << 11) | (green << 5) | blue).to_bytes(2, "little"))
    return bytes(result)


def memo_background(tool_ui):
    return tool_background(tool_ui["surface"], tool_ui["memo_face"], MEMO_ART_SIZE)


def round_tool_images():
    pack = json.loads(ROUND_TOOL_ART.read_bytes(), object_pairs_hook=unique_fields)
    require_fields(pack, set(ROUND_TOOL_SIZES), "round tool art")
    images = {}
    for name, (width, height) in ROUND_TOOL_SIZES.items():
        layer = pack[name]
        require_fields(layer, {"width", "height", "data"}, name)
        if (layer["width"], layer["height"]) != (width, height):
            raise ValueError(f"round tool art {name} has unexpected dimensions")
        pixels = zlib.decompress(base64.b64decode(layer["data"], validate=True))
        if len(pixels) != width * height * 3:
            raise ValueError(f"round tool art {name} has an invalid RGB565A8 size")
        images[name] = (width, height, pixels)
    return images


CLOCK_ART_SIZE = 90
LEGACY_MEMO = {
    "background_color": COLOR, "text_color": COLOR, "muted_color": COLOR,
    "button_color": COLOR, "delete_color": COLOR, "font": "font_puhui_14_1",
    "font_px": (14, 14), "line_height": (18, 18),
    "title": {**REGION, "label": MEMO_LABEL},
    "counter": REGION,
    "note": {**REGION, "radius": (0, 90), "padding": (0, 24), "line_space": (0, 12), "color": COLOR},
    "status": REGION,
    "previous": {**REGION, "radius": (0, 90), "label": MEMO_LABEL, "on_click": "Previous"},
    "next": {**REGION, "radius": (0, 90), "label": MEMO_LABEL, "on_click": "Next"},
    "delete": {**REGION, "radius": (0, 90), "label": MEMO_LABEL, "on_click": "ConfirmDelete"},
    "labels": dict.fromkeys((*display_scene.MESSAGES, "empty", "loading", "cancel", "confirm"), MEMO_LABEL),
}
LIMITS = {
    "screen": {"width": (360, 360), "height": (360, 360)},
    "swipe": {
        "min_distance": (1, 359), "edge_depth": (1, 179), "center_half_range": (0, 179),
    },
    "home": {
        "chat_width": (1, 360), "chat_height": (1, 360),
        "chat_offset_x": OFFSET, "chat_offset_y": OFFSET,
    },
    "muyu": {
        "image_offset_x": OFFSET, "image_offset_y": OFFSET, "image_scale": (1, 256),
        "strike_scale": (1, 256), "strike_ms": (1, 10000),
        "count_limit": (1, 999),
        "increment_offset_x": OFFSET, "increment_offset_y": OFFSET,
        "increment_rise": (0, 360), "increment_ms": (1, 10000),
    },
    "pomodoro": {
        "background_color": COLOR,
        "track": {"diameter": SIZE, "stroke": (1, 180), "color": COLOR},
        "progress": {
            "diameter": SIZE, "stroke": (1, 180), "rotation": (0, 359),
            "color": COLOR,
        },
        "time_label": {
            "width": SIZE, "height": SIZE, "offset_x": OFFSET, "top": (0, 359),
            "color": COLOR, "font": "lv_font_montserrat_40",
        },
        "start_knob": {"asset": "time_start"},
        "end_knob": {"asset": "time_end", "on_drag": "end_knob_event_handler"},
        "pause_resume": {
            "width": SIZE, "height": SIZE, "offset_x": OFFSET, "offset_y": OFFSET,
            "on_click": "toggle_btn_event_handler",
        },
    },
    "sleep": {
        "background_color": COLOR,
        "track": {"diameter": SIZE, "stroke": (1, 180), "color": COLOR},
        "range": {
            "diameter": SIZE, "stroke": (1, 180), "rotation": (0, 359),
            "color": COLOR,
        },
        "time_labels": {
            "offset_x": OFFSET, "offset_y": OFFSET,
            "hour_width": SIZE, "separator_width": SIZE, "minute_width": SIZE, "period_width": SIZE,
            "column_gap": (0, 30), "row_gap": (0, 30),
            "color": COLOR, "font": "lv_font_montserrat_20",
        },
        "duration_label": {
            "offset_x": OFFSET, "offset_y": OFFSET, "color": COLOR, "font": "lv_font_montserrat_32",
        },
        "center_toggle": {
            "width": SIZE, "height": SIZE, "offset_x": OFFSET, "offset_y": OFFSET,
            "on_click": "center_btn_event_handler",
        },
        "start_knob": {"asset": "time_start"},
        "end_knob": {"asset": "time_sleep", "pressed_scale": (256, 512), "on_drag": "end_knob_event_handler"},
    },
    "time_up": {
        "background_color": COLOR,
        "origin_time": {
            "offset_x": OFFSET, "offset_y": OFFSET, "color": COLOR, "font": "lv_font_montserrat_40",
        },
        "control_labels": {"color": COLOR, "font": "lv_font_montserrat_20"},
        "snooze": {
            "width": SIZE, "height": SIZE, "offset_x": OFFSET, "offset_y": OFFSET,
            "radius": (0, 180), "color": COLOR, "label": LABEL_TEXT, "on_click": "remind_later_btn_event_handler",
        },
        "stop_slider": {
            "container_width": SIZE, "container_height": SIZE, "width": SIZE, "height": SIZE,
            "offset_x": OFFSET, "offset_y": OFFSET, "radius": (0, 180), "track_color": COLOR,
            "progress_color": COLOR, "touch_padding": (0, 30), "asset": "time_sleep",
            "label": LABEL_TEXT, "on_slide": "slider_event_handler",
        },
    },
}
SCENE_LAYOUTS = {
    "DUMMY": "home", "MUYU": "muyu", "MEMO": "memo", "SLEEP": "sleep",
    "POMODORO": "pomodoro", "SHELL": "tool_ui", "TIME_UP": "time_up",
}
GFX_NAME = re.compile(r"[a-z][a-z_0-9]*")
RESOURCE_MEMBER = re.compile(r"[A-Za-z_0-9-]+\.[a-z]+")
CPP_SOURCE = re.compile(r"(?:[\w-]+/)*[\w-]+\.cc")
CPP_ENTRY = re.compile(r"\w+::\w+")
EMOTE_EVENT = re.compile(r"EMOTE_MGR_EVT_[A-Z]+")
OVERLAY_BINDINGS = {
    "resource_image": re.compile(r"artifacts/[\w-]+/assets-8m\.bin"),
    "layout_member": RESOURCE_MEMBER,
    "listening": {
        "object": GFX_NAME, "asset": RESOURCE_MEMBER, "fps": (1, 60), "status_asset": RESOURCE_MEMBER,
        "source": CPP_SOURCE, "entry": CPP_ENTRY, "event": EMOTE_EVENT,
    },
    "caption": {
        "object": GFX_NAME, "font_asset": RESOURCE_MEMBER, "status_asset": RESOURCE_MEMBER,
        "source": CPP_SOURCE, "entry": CPP_ENTRY, "event": EMOTE_EVENT,
    },
    "status_bar": {
        "status_object": GFX_NAME, "charge_object": GFX_NAME, "battery_object": GFX_NAME,
        "clock_object": GFX_NAME, "clock_timer": GFX_NAME,
        "battery_asset": RESOURCE_MEMBER, "charge_asset": RESOURCE_MEMBER,
        "source": CPP_SOURCE, "entry": CPP_ENTRY, "event": EMOTE_EVENT,
    },
    "notification": {
        "object": GFX_NAME, "status_asset": RESOURCE_MEMBER,
        "source": CPP_SOURCE, "entry": CPP_ENTRY, "event": EMOTE_EVENT,
    },
    "wifi_setup": {
        "object": GFX_NAME, "source": CPP_SOURCE, "entry": CPP_ENTRY, "event": EMOTE_EVENT,
    },
}


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate layout field")
    return result


def require_fields(data, expected, label):
    if not isinstance(data, dict):
        raise ValueError(f"{label} must be an object")
    missing, extra = set(expected) - data.keys(), data.keys() - set(expected)
    if missing or extra:
        raise ValueError(f"{label}: missing {sorted(missing)}, unexpected {sorted(extra)}")


def validate_fields(data, rules, label):
    require_fields(data, rules, label)
    for field, rule in rules.items():
        value = data[field]
        key = f"{label}.{field}" if label else field
        if isinstance(rule, dict):
            validate_fields(value, rule, key)
        elif rule is COLOR:
            if not isinstance(value, str) or not COLOR.fullmatch(value):
                raise ValueError(f"{key} must be a #RRGGBB color")
        elif rule is LABEL_TEXT:
            if not isinstance(value, str) or not LABEL_TEXT.fullmatch(value) or not value.strip():
                raise ValueError(f"{key} must be a short, printable ASCII label")
        elif rule is MEMO_LABEL:
            if not isinstance(value, str) or not rule.fullmatch(value) or not value.strip():
                raise ValueError(f"{key} must be a short printable label")
        elif isinstance(rule, re.Pattern):
            if not isinstance(value, str) or not rule.fullmatch(value):
                raise ValueError(f"{key} must match {rule.pattern}")
        elif isinstance(rule, str):
            if value != rule:
                raise ValueError(f"{key} must be {rule}")
        else:
            minimum, maximum = rule
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError(f"{key} must be an integer in [{minimum}, {maximum}]")


def validate_scenes(scenes, *, schema=SCHEMA):
    if not isinstance(scenes, list):
        raise ValueError("scenes must be an array")
    seen = set()
    scene_layouts = {key: value for key, value in SCENE_LAYOUTS.items()
                     if (key != "MEMO" or schema in (SCHEMA, LEGACY_SHARED_SCHEMA, LEGACY_OBJECT_SCHEMA, LEGACY_MEMO_SCHEMA))
                     and (key != "SHELL" or schema == SCHEMA)}
    for scene in scenes:
        fields = {"id", "label", "source", "layout", "in_swipe_cycle"}
        if schema != LEGACY_TIMER_SCHEMA and isinstance(scene, dict) and scene.get("id") == "DUMMY":
            fields.add("overlays")
        require_fields(scene, fields, "scene")
        name = scene["id"]
        if not isinstance(name, str) or name not in scene_layouts or name in seen:
            raise ValueError(f"unexpected or repeated scene ID: {name}")
        seen.add(name)
        in_swipe_cycle = name != "TIME_UP"
        expected = None if schema == LEGACY_TIMER_SCHEMA and name in ("SLEEP", "TIME_UP") else scene_layouts[name]
        if name == "MEMO" and schema == SCHEMA:
            expected = "tool_ui"
        if scene["layout"] != expected or scene["in_swipe_cycle"] is not in_swipe_cycle:
            raise ValueError(f"{name}: invalid layout or swipe participation")
        if "overlays" in fields and scene["overlays"] != "home_overlays":
            raise ValueError(f"{name}: invalid overlay reference")
        if not isinstance(scene["label"], str) or not scene["label"].strip():
            raise ValueError(f"{name}: label is required")
        source = scene["source"]
        if not isinstance(source, str) or not CPP_SOURCE.fullmatch(source):
            raise ValueError(f"{name}: expected a board-relative C++ source path")
    if seen != scene_layouts.keys():
        raise ValueError(f"scenes missing IDs: {sorted(scene_layouts.keys() - seen)}")
    if tuple(scene["id"] for scene in scenes) != tuple(scene_layouts):
        raise ValueError(f"scenes must follow the registered LVGL order: {', '.join(scene_layouts)}")


def validate_rect(screen, name, width, height, offset_x, offset_y, *, top_aligned=False):
    # LVGL divides each size before subtracting, including for odd control dimensions.
    x = screen["width"] // 2 - width // 2 + offset_x
    y = offset_y if top_aligned else screen["height"] // 2 - height // 2 + offset_y
    if x < 0 or y < 0 or x + width > screen["width"] or y + height > screen["height"]:
        raise ValueError(f"{name} exceeds screen bounds")


def migrate_memo(memo, screen):
    """Map an edited v4 memo layout to the object format without moving its regions."""
    validate_fields(memo, LEGACY_MEMO, "memo")
    labels = memo["labels"]
    font = memo["font"]
    foreground, muted = memo["text_color"], memo["muted_color"]
    note = memo["note"]
    padding = note["padding"]

    def rect(name):
        item = memo[name]
        w, h, dx, dy = (item[key] for key in REGION)
        return [screen["width"] // 2 - w // 2 + dx, screen["height"] // 2 - h // 2 + dy, w, h]

    def obj(name, kind, bounds, style, **props):
        return dict(name=name, type=kind, rect=bounds, style=style, **props)

    body = [padding, padding, note["width"] - 2 * padding, note["height"] - 2 * padding]
    styles = {
        "text": {"font": font, "foreground": foreground},
        "muted": {"font": font, "foreground": muted},
        "paper": {"fill": note["color"], "radius": note["radius"]},
        "note": {"font": font, "foreground": foreground, "align": "left", "line_space": note["line_space"],
                 "scrollbar_color": muted, "scrollbar_width": 2},
    }
    objects = [
        obj("title", "label", rect("title"), "text", text=memo["title"]["label"]),
        obj("counter", "label", rect("counter"), "muted", bind="counter"),
        obj("paper", "panel", rect("note"), "paper"),
        obj("note", "scroll_text", body, "note", parent="paper", bind="note",
            show=["single", "browse", "confirm", "deleting"]),
        obj("empty_hint", "label", body, "note", parent="paper", text=labels["empty"], show=["empty"]),
        obj("loading", "label", body, "note", parent="paper", text=labels["loading"], show=["loading"]),
        obj("status", "label", rect("status"), "muted", bind="status"),
    ]
    ordinary = ["loading", "empty", "single", "browse", "deleting"]
    for name, action, enable in (("previous", "previous", "has_previous"), ("next", "next", "has_next"),
                                 ("delete", "request_delete", "has_note")):
        styles[name] = {**styles["text"], "radius": memo[name]["radius"],
                        "fill": memo["delete_color" if name == "delete" else "button_color"]}
        objects.append(obj(name, "button", rect(name), name, text=memo[name]["label"],
                           action=action, enable=enable, show=ordinary))
    objects += [
        obj("cancel", "button", rect("previous"), "previous", text=labels["cancel"],
            action="cancel_delete", show=["confirm"]),
        obj("confirm", "button", rect("next"), "next", text=labels["confirm"],
            action="submit_delete", show=["confirm"]),
    ]
    return {"background_color": memo["background_color"], "styles": styles, "objects": objects,
            "messages": {name: labels[name] for name in display_scene.MESSAGES}}


def resolve_colors(data, rules, colors, label):
    if not isinstance(data, dict):
        return
    for field, rule in rules.items():
        value = data.get(field)
        if isinstance(rule, dict):
            resolve_colors(value, rule, colors, f"{label}.{field}")
        elif rule is COLOR and isinstance(value, dict):
            require_fields(value, {"color_token"}, f"{label}.{field}")
            token = value["color_token"]
            if not isinstance(token, str) or token not in colors:
                raise ValueError(f"{label}.{field}: unknown color token")
            data[field] = colors[token]


def apply_shared_layout(layout):
    shared = layout["shared"]
    require_fields(shared, {"colors", "components"}, "shared")
    colors = shared["colors"]
    if not isinstance(colors, dict):
        raise ValueError("shared.colors must be an object")
    for name, color in colors.items():
        if not display_scene.NAME.fullmatch(name) or not isinstance(color, str) or not COLOR.fullmatch(color):
            raise ValueError(f"shared.colors.{name}: expected a named #RRGGBB color")
    for name, rules in LIMITS.items():
        resolve_colors(layout[name], rules, colors, name)
    resolve_colors(layout["tool_ui"], TOOL_UI, colors, "tool_ui")
    if "memo" in layout:
        memo = layout["memo"]
        display_scene.fields(memo, {"background_color", "messages", "styles", "objects"}, set(), "memo")
        styles = memo["styles"]
        if not isinstance(styles, dict):
            raise ValueError("memo.styles must be an object")
        resolve_colors(memo, {"background_color": COLOR, "styles": dict.fromkeys(styles, display_scene.STYLE_FIELDS)},
                       colors, "memo")
    components = shared["components"]
    if not isinstance(components, dict):
        raise ValueError("shared.components must be an object")
    for name, component in components.items():
        resolve_colors(component, {"style": display_scene.STYLE_FIELDS}, colors, f"shared.components.{name}")
    display_scene.validate_components(components)


def memo_scene(layout):
    return display_scene.compile_memo(layout["memo"], layout["screen"], layout["shared"]["components"])


def parse_layout(raw):
    layout = json.loads(raw, object_pairs_hook=unique_fields)
    schema = layout.get("schema") if isinstance(layout, dict) else None
    base_fields = {"schema", "scenes", "home_overlays", *LIMITS}
    if schema in (LEGACY_MEMO_SCHEMA, LEGACY_OBJECT_SCHEMA):
        require_fields(layout, base_fields | {"memo"}, "layout")
        if schema == LEGACY_MEMO_SCHEMA:
            validate_fields(layout["screen"], LIMITS["screen"], "screen")
            layout["memo"] = migrate_memo(layout["memo"], layout["screen"])
        layout["shared"] = {"colors": {}, "components": {}}
        layout["schema"] = SCHEMA
    elif schema == LEGACY_SHARED_SCHEMA:
        require_fields(layout, base_fields | {"memo", "shared"}, "layout")
        layout["schema"] = SCHEMA
    elif schema in (LEGACY_SCHEMA, LEGACY_TIMER_SCHEMA, LEGACY_OVERLAY_SCHEMA):
        fields = {"schema", "screen", "swipe", "home", "muyu"}
        if schema != LEGACY_SCHEMA:
            fields.update(("pomodoro", "scenes"))
        if schema == LEGACY_OVERLAY_SCHEMA:
            fields.update(("sleep", "time_up", "home_overlays"))
        require_fields(layout, fields, "layout")
        current = json.loads(LAYOUT.read_bytes(), object_pairs_hook=unique_fields)
        if schema == LEGACY_SCHEMA:
            layout.update(pomodoro=current["pomodoro"], scenes=current["scenes"])
        else:
            validate_scenes(layout["scenes"], schema=schema)
            if schema == LEGACY_TIMER_SCHEMA:
                for scene in layout["scenes"]:
                    scene["layout"] = SCENE_LAYOUTS[scene["id"]]
                    if scene["id"] == "DUMMY":
                        scene["overlays"] = "home_overlays"
            default_memo = next(scene for scene in current["scenes"] if scene["id"] == "MEMO")
            layout["scenes"].insert(tuple(SCENE_LAYOUTS).index("MEMO"), default_memo)
        for name in ("sleep", "time_up", "home_overlays", "shared"):
            layout.setdefault(name, current[name])
        layout["schema"] = SCHEMA
    if schema in (LEGACY_SCHEMA, LEGACY_TIMER_SCHEMA, LEGACY_OVERLAY_SCHEMA, LEGACY_MEMO_SCHEMA,
                  LEGACY_OBJECT_SCHEMA, LEGACY_SHARED_SCHEMA):
        if schema not in (LEGACY_SCHEMA, LEGACY_MEMO_SCHEMA, LEGACY_OBJECT_SCHEMA, LEGACY_SHARED_SCHEMA):
            layout["scenes"][tuple(SCENE_LAYOUTS).index("MEMO")] = {
                **layout["scenes"][tuple(SCENE_LAYOUTS).index("MEMO")], "layout": "memo"
            }
        validate_scenes(layout["scenes"], schema=LEGACY_SHARED_SCHEMA if schema != LEGACY_SCHEMA else SCHEMA)
        current = json.loads(LAYOUT.read_bytes(), object_pairs_hook=unique_fields)
        layout["tool_ui"] = current["tool_ui"]
        shared = layout["shared"]
        if isinstance(shared, dict) and isinstance(shared.get("colors"), dict):
            shared["colors"] = {**current["shared"]["colors"], **shared["colors"]}
        if schema != LEGACY_SCHEMA:
            layout["scenes"].insert(tuple(SCENE_LAYOUTS).index("SHELL"),
                                    next(scene for scene in current["scenes"] if scene["id"] == "SHELL"))
        next(scene for scene in layout["scenes"] if scene["id"] == "MEMO")["layout"] = "tool_ui"
        for section, key in (("muyu", "count_offset_x"), ("muyu", "count_offset_y"),
                             ("pomodoro", "animation"), ("sleep", "dial")):
            if isinstance(layout[section], dict):
                layout[section].pop(key, None)
        for section, key in (("pomodoro", "progress"), ("sleep", "range")):
            field = layout[section].get(key) if isinstance(layout[section], dict) else None
            if isinstance(field, dict):
                field.pop("asset", None)
    # Old descriptions may retain their paper scene for tooling that reads an archived layout.
    display_scene.fields(layout, base_fields | {"shared", "tool_ui"}, {"memo", "tool_scenes", "backgrounds", "sample_pages"}, "layout")
    if layout["schema"] != SCHEMA:
        raise ValueError(f"schema must be {SCHEMA}")
    defaults = json.loads(LAYOUT.read_bytes())
    # Optional examples have a separate registry so archived and daily page orders stay identical.
    samples = layout.setdefault("sample_pages", defaults["sample_pages"])
    if not isinstance(samples, list) or len(samples) != 1:
        raise ValueError("sample_pages: expected the SIP sample")
    sample = samples[0]
    require_fields(sample, {"id", "label", "source", "layout", "in_swipe_cycle"}, "sample_pages")
    if (sample["id"] != "SIP" or sample["layout"] != "tool_ui" or sample["in_swipe_cycle"] is not True
            or sample["source"] != "customer_ui/sip_page.cc"
            or not isinstance(sample["label"], str) or not sample["label"].strip()):
        raise ValueError("sample_pages: invalid SIP page")
    if isinstance(layout["tool_ui"], dict):
        for name in ("memo_face", "clock", "woodfish", "shell_face", "sip"):
            layout["tool_ui"].setdefault(name, defaults["tool_ui"][name])
        memo_face = layout["tool_ui"]["memo_face"]
        if isinstance(memo_face, dict):
            for name in ("confirm_gap", "confirm_inset"):
                memo_face.setdefault(name, defaults["tool_ui"]["memo_face"][name])
    for name in ("tool_scenes", "backgrounds"):
        layout.setdefault(name, defaults[name])
    needs_default_button = schema != SCHEMA
    if isinstance(layout["tool_scenes"], dict):
        # Earlier v7 layouts described the memo list with tool_ui tokens alone.
        layout["tool_scenes"].setdefault("memo", defaults["tool_scenes"]["memo"])
        layout["tool_scenes"].setdefault("sip", defaults["tool_scenes"]["sip"])
        for objects in layout["tool_scenes"].values():
            if isinstance(objects, dict):
                for spec in objects.values():
                    if isinstance(spec, dict) and spec.get("type") == "button":
                        needs_default_button = needs_default_button or "component" not in spec
                        spec.setdefault("component", "pill_button")
    shared = layout.get("shared")
    if needs_default_button and isinstance(shared, dict) and isinstance(shared.get("components"), dict):
        shared["components"].setdefault("pill_button", defaults["shared"]["components"]["pill_button"])
    validate_backgrounds(layout["backgrounds"])
    apply_shared_layout(layout)
    validate_fields(layout["tool_ui"], TOOL_UI, "tool_ui")
    compiled = tool_scenes.compile_scenes(layout)
    tool_ui = layout["tool_ui"]
    fish = tool_ui["woodfish"]
    if (fish["y"] + fish["height"] > fish["count_y"] or fish["count_y"] + 44 > fish["caption_y"]
            or fish["mallet_x"] + ROUND_TOOL_SIZES["Mallet"][0] > fish["width"]):
        raise ValueError("woodfish: conflicting artwork and counter bands")
    shell = tool_ui["shell_face"]
    if (shell["figure_y"] + ROUND_TOOL_SIZES["ShellFigure"][1] > shell["name_y"]
            or shell["axes_y"] + 18 > shell["details_y"]
            or shell["archive_values_y"] + 3 * shell["archive_row_height"] > shell["details_y"]):
        raise ValueError("shell_face: conflicting figure, readings, or action bands")
    memo_face = tool_ui["memo_face"]
    sip = compiled["sip"]
    for name, spec in sip.items():
        x, y, w, h = spec["rect"]
        if max(abs(x - 180), abs(x + w - 180)) ** 2 + max(abs(y - 180), abs(y + h - 180)) ** 2 > 172 ** 2:
            raise ValueError(f"sip.{name} exceeds the content safe radius")
    a, b = sip["undo"]["rect"], sip["add"]["rect"]
    if a[0] + a[2] > b[0] or min(*a[2:], *b[2:]) < 48:
        raise ValueError("sip buttons overlap or have a small touch area")
    memo = compiled["memo"]
    for name, spec in memo.items():
        x, y, width, height = spec["rect"]
        dx = max(abs(x - 180), abs(x + width - 180))
        dy = max(abs(y - 180), abs(y + height - 180))
        if dx * dx + dy * dy > 172 ** 2:
            raise ValueError(f"memo.{name} exceeds the content safe radius")
    if memo["list"]["rect"][2] <= 2 * memo_face["row_inset"] + memo_face["check_size"] + memo_face["row_gap"]:
        raise ValueError("memo.list has no room for the note text")
    cancel_x, cancel_y, cancel_w, cancel_h = memo["cancel"]["rect"]
    remove_x, remove_y, remove_w, remove_h = memo["remove"]["rect"]
    if (max(cancel_x, remove_x) < min(cancel_x + cancel_w, remove_x + remove_w) and
            max(cancel_y, remove_y) < min(cancel_y + cancel_h, remove_y + remove_h)):
        raise ValueError("memo confirmation buttons overlap")
    if memo_face["scroll_radius"] + memo_face["scroll_stroke"] / 2 > 172:
        raise ValueError("memo scroll arc exceeds the safe radius")
    clock = tool_ui["clock"]
    if (clock["radius"] + clock["arc_width"] / 2 > clock["ring_outer"] or
            clock["point_radius"] + clock["touch_size"] / 2 > clock["ring_outer"] or
            not 0 <= clock["radius"] - clock["point_radius"] < clock["touch_size"] / 2 or
            clock["readout_y"] + clock["readout_height"] > clock["status_y"] or
            clock["status_y"] + 16 > clock["mode_y"] or
            clock["mode_y"] + clock["touch_size"] > clock["action_y"]):
        raise ValueError("clock: conflicting safe radius or control bands")
    for half_width, y in ((clock["mode_width"] + clock["gap"] / 2, clock["mode_y"]),
                          (clock["action_width"] / 2 + clock["gap"] + clock["touch_size"], clock["action_y"]),
                          (clock["action_width"] + clock["gap"] / 2, clock["action_y"])):
        if half_width ** 2 + (y + clock["touch_size"] - 180) ** 2 > 172 ** 2:
            raise ValueError("clock: controls exceed the safe radius")
    validate_fields({name: layout[name] for name in LIMITS}, LIMITS, "")
    validate_fields(layout["home_overlays"], OVERLAY_BINDINGS, "home_overlays")
    validate_scenes(layout["scenes"])

    home = layout["home"]
    screen = layout["screen"]
    validate_rect(screen, "home chat hit region", home["chat_width"], home["chat_height"],
                  home["chat_offset_x"], home["chat_offset_y"])
    if layout["muyu"]["strike_scale"] > layout["muyu"]["image_scale"]:
        raise ValueError("muyu.strike_scale exceeds muyu.image_scale")
    if "memo" in layout:
        memo_scene(layout)
    for section, indicator in (("pomodoro", "progress"), ("sleep", "range")):
        dial = layout[section]
        for name in ("track", indicator):
            ring = dial[name]
            if ring["stroke"] > ring["diameter"] // 2:
                raise ValueError(f"{section}.{name}.stroke exceeds the ring radius")
        if dial[indicator]["diameter"] > dial["track"]["diameter"]:
            raise ValueError(f"{section} indicator exceeds the track diameter")
    pomodoro = layout["pomodoro"]
    label = pomodoro["time_label"]
    validate_rect(screen, "pomodoro time label", label["width"], label["height"], label["offset_x"],
                  label["top"], top_aligned=True)
    for section, name in (("pomodoro", "pause_resume"), ("sleep", "center_toggle"),
                          ("time_up", "snooze"), ("time_up", "stop_slider")):
        control = layout[section][name]
        validate_rect(screen, f"{section}.{name}", control["width"], control["height"],
                      control["offset_x"], control["offset_y"])
    slider = layout["time_up"]["stop_slider"]
    validate_rect(screen, "time_up slider container", slider["container_width"], slider["container_height"],
                  slider["offset_x"], slider["offset_y"])
    if (slider["width"] > slider["container_width"] or slider["height"] > slider["container_height"]
            or slider["width"] < slider["height"]):
        raise ValueError("time_up stop slider must fit its container and have a horizontal track")
    time_labels = layout["sleep"]["time_labels"]
    text_width = sum(time_labels[field] for field in ("hour_width", "separator_width", "minute_width", "period_width"))
    # Montserrat 20 occupies a 22 px row in LVGL.
    validate_rect(screen, "sleep time labels", text_width + 3 * time_labels["column_gap"],
                  3 * 22 + 2 * time_labels["row_gap"],
                  time_labels["offset_x"], time_labels["offset_y"])
    return layout


def load_layout(path=LAYOUT):
    return parse_layout(path.read_bytes())


def header_defines(data, rules, prefix):
    for key, rule in rules.items():
        value = data[key]
        name = f"{prefix}_{key.upper()}"
        if isinstance(rule, dict):
            yield from header_defines(value, rule, name)
        else:
            if rule is COLOR:
                value = "0x" + value[1:]
            elif rule is LABEL_TEXT or rule is MEMO_LABEL:
                value = json.dumps(value)
            yield f"#define {name} {value}"


def validate_backgrounds(value):
    require_fields(value, {"policy", "max_bytes", "resources"}, "backgrounds")
    expected = [("woodfish", "woodfish", 90), ("memo", "memo_face", 120),
                ("timer", "clock.timer", 90), ("alarm", "clock.alarm", 90), ("shell", "shell_face", 90)]
    if value["policy"] not in ("startup", "on_demand") or type(value["max_bytes"]) is not int or not 259200 <= value["max_bytes"] <= 1296000:
        raise ValueError("backgrounds: invalid cache policy or budget")
    if value["resources"] != [dict(id=name, theme=theme, source_size=size) for name, theme, size in expected]:
        raise ValueError("backgrounds: resource registry differs from generated art")


def header_text(layout):
    lines = ["// Generated from display-menu-layout.json", "#pragma once"]
    for section, fields in LIMITS.items():
        lines.append("")
        lines.extend(header_defines(layout[section], fields, f"DESKBOT_DISPLAY_{section.upper()}"))
    lines.extend(header_defines(layout["tool_ui"], TOOL_UI, "DESKBOT_TOOL"))
    pill = layout["shared"]["components"].get("pill_button", {})
    lines.append(f'#define DESKBOT_TOOL_PILL_PRESSED_OPACITY {pill.get("style", {}).get("pressed_opacity", 178)}')
    memo = next(scene for scene in layout["scenes"] if scene["id"] == "MEMO")
    lines += [f'#define DESKBOT_DISPLAY_MEMO_PAGE_ID "{memo["id"]}"',
              f'#define DESKBOT_DISPLAY_MEMO_IN_SWIPE_CYCLE {int(memo["in_swipe_cycle"])}']
    for sample in layout["sample_pages"]:
        lines.append(f'#define DESKBOT_DISPLAY_{sample["id"]}_PAGE_ID "{sample["id"]}"')
    lines.extend(("#ifdef __cplusplus", tool_scenes.header(layout)))
    lines.append(f'#define DESKBOT_BACKGROUND_CACHE_BYTES {layout["backgrounds"]["max_bytes"]}')
    lines.append(f'#define DESKBOT_BACKGROUND_PRELOAD {int(layout["backgrounds"]["policy"] == "startup")}')
    lines.append("namespace deskbot_tool_face { enum class BackgroundKind { Woodfish, Memo, Timer, Alarm, Shell, Count }; }")
    lines.append("#endif")
    pixels = memo_background(layout["tool_ui"])
    lines.extend(("", "#if defined(DESKBOT_INCLUDE_MEMO_ART) || defined(DESKBOT_INCLUDE_BACKGROUND_ART)",
                  f"#define DESKBOT_MEMO_ART_SIZE {MEMO_ART_SIZE}",
                  "alignas(4) inline constexpr unsigned char kMemoBackground[] = {"))
    lines.extend("    " + ", ".join(f"0x{pixel:02x}" for pixel in pixels[i:i + 24]) + ","
                 for i in range(0, len(pixels), 24))
    lines.extend(("};", "#endif"))
    lines.extend(("", "#if defined(DESKBOT_INCLUDE_CLOCK_ART) || defined(DESKBOT_INCLUDE_BACKGROUND_ART)",
                  f"#define DESKBOT_CLOCK_ART_SIZE {CLOCK_ART_SIZE}"))
    for name in ("timer", "alarm"):
        pixels = tool_background(layout["tool_ui"]["surface"], layout["tool_ui"]["clock"][name], CLOCK_ART_SIZE)
        lines.append(f"alignas(4) inline constexpr unsigned char kClock{name.title()}Background[] = {{")
        lines.extend("    " + ", ".join(f"0x{pixel:02x}" for pixel in pixels[i:i + 24]) + ","
                     for i in range(0, len(pixels), 24))
        lines.append("};")
    lines.append("#endif")
    size = ROUND_TOOL_BACKGROUND_SIZE
    for group, names, theme in (
        ("WOODFISH", ("Woodfish", "Mallet", "WoodfishIcon"), "woodfish"),
        ("SHELL", ("ShellFigure", "ShellIcon"), "shell_face"),
    ):
        if group == "WOODFISH":
            images = round_tool_images()
        lines.extend(("", f"#ifdef DESKBOT_INCLUDE_{group}_ART"))
        sources = {name: images[name] for name in names}
        for name, (width, height, pixels) in sources.items():
            lines.extend((f"inline constexpr int k{name}Width = {width}, k{name}Height = {height};",
                          f"alignas(4) inline constexpr unsigned char k{name}Pixels[] = {{"))
            lines.extend("    " + ", ".join(f"0x{pixel:02x}" for pixel in pixels[i:i + 24]) + ","
                         for i in range(0, len(pixels), 24))
            lines.append("};")
        lines.append("#endif")
    lines.append("#ifdef DESKBOT_INCLUDE_BACKGROUND_ART")
    for group, theme in (("Woodfish", "woodfish"), ("Shell", "shell_face")):
        pixels = tool_background(layout["tool_ui"]["surface"], layout["tool_ui"][theme], size)
        lines.extend((f"inline constexpr int k{group}BackgroundWidth = {size}, k{group}BackgroundHeight = {size};",
                      f"alignas(4) inline constexpr unsigned char k{group}BackgroundPixels[] = {{"))
        lines.extend("    " + ", ".join(f"0x{pixel:02x}" for pixel in pixels[i:i + 24]) + "," for i in range(0, len(pixels), 24))
        lines.append("};")
    lines.append("#endif")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", type=Path, default=LAYOUT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        source = header_text(load_layout(args.layout))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(source.encode("ascii"))
    except (OSError, ValueError) as error:
        parser.exit(1, f"{args.layout}: {error}\n")


if __name__ == "__main__":
    main()
