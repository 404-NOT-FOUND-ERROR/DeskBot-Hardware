"""Compile the round memo scene into display objects and LVGL descriptors."""

import json
import re


COLOR = re.compile(r"#[0-9a-fA-F]{6}")
NAME = re.compile(r"[a-z][a-z_0-9]*")
MEMO_LABEL = re.compile(r"[ -~\u3000-\u303f\u4e00-\u9fff\uff00-\uffef]{1,24}")
FONTS = {"font_puhui_14_1": (14, 18), "lv_font_montserrat_18": (18, 21)}
VIEWS = ("loading", "empty", "single", "browse", "confirm", "deleting")
KINDS = ("panel", "label", "scroll_text", "button")
BINDINGS = ("none", "note", "counter", "status")
CONDITIONS = ("always", "has_previous", "has_next", "has_note")
ACTION_CONDITIONS = {
    "previous": "has_previous", "next": "has_next", "request_delete": "has_note",
    "cancel_delete": "always", "submit_delete": "always",
}
VERTICAL_ALIGN = ("top", "center")
MESSAGES = ("deleting", "removed", "missing", "storage_error", "delete_prompt")
STYLE_FIELDS = {
    "fill": COLOR, "foreground": COLOR, "font": FONTS, "align": ("left", "center"),
    "vertical_align": VERTICAL_ALIGN,
    "radius": (0, 180), "line_space": (0, 12), "letter_space": (0, 3), "pressed_opacity": (0, 255),
    "disabled_opacity": (0, 255), "scrollbar_color": COLOR, "scrollbar_width": (0, 8),
}


def fields(value, required, optional, label):
    if not isinstance(value, dict) or not required <= value.keys() <= required | optional:
        raise ValueError(f"{label}: expected fields {sorted(required)} and optional {sorted(optional)}")


def label_text(value, label):
    if not isinstance(value, str) or not MEMO_LABEL.fullmatch(value) or not value.strip():
        raise ValueError(f"{label}: expected a short printable label")


def validate_styles(styles, label):
    if not isinstance(styles, dict):
        raise ValueError(f"{label}: expected styles by name")
    for name, style in styles.items():
        if not NAME.fullmatch(name):
            raise ValueError(f"{label}: invalid name {name}")
        fields(style, set(), STYLE_FIELDS.keys(), f"{label}.{name}")
        for key, value in style.items():
            rule = STYLE_FIELDS[key]
            if rule is COLOR:
                valid = isinstance(value, str) and COLOR.fullmatch(value)
            elif key in ("font", "align", "vertical_align"):
                valid = isinstance(value, str) and value in rule
            else:
                valid = type(value) is int and rule[0] <= value <= rule[1]
            if not valid:
                raise ValueError(f"{label}.{name}.{key}: invalid value")


def validate_components(components):
    if not isinstance(components, dict):
        raise ValueError("shared.components: expected components by name")
    for name, component in components.items():
        if not NAME.fullmatch(name):
            raise ValueError(f"shared.components: invalid name {name}")
        fields(component, {"type", "style"}, set(), f"shared.components.{name}")
        if component["type"] not in KINDS:
            raise ValueError(f"shared.components.{name}: invalid type")
    validate_styles({name: component["style"] for name, component in components.items()}, "shared.components")


def resolved_style(kind, style):
    font_px, line_height = FONTS[style.get("font", "font_puhui_14_1")]
    return {
        "fill": None, "foreground": "#ffffff", "radius": 0, "align": "center",
        "vertical_align": "top" if kind == "scroll_text" else "center",
        "line_space": 0, "letter_space": 0,
        "pressed_opacity": 153, "disabled_opacity": 102, "scrollbar_color": "#817367",
        "scrollbar_width": 0, "font_px": font_px, "line_height": line_height, **style,
    }


def compile_memo(memo, screen, components=None):
    fields(memo, {"background_color", "messages", "styles", "objects"}, set(), "memo")
    background = memo["background_color"]
    if not isinstance(background, str) or not COLOR.fullmatch(background):
        raise ValueError("memo.background_color must be a #RRGGBB color")
    messages = memo["messages"]
    fields(messages, set(MESSAGES), set(), "memo.messages")
    for name, value in messages.items():
        label_text(value, f"memo.messages.{name}")
    styles = memo["styles"]
    validate_styles(styles, "memo.styles")
    components = {} if components is None else components
    nodes = memo["objects"]
    if not isinstance(nodes, list) or not nodes:
        raise ValueError("memo.objects must be a nonempty array")

    width, height = screen["width"], screen["height"]
    center_x, center_y = width / 2, height / 2
    items = []
    by_name = {}
    parents = [-1]
    for node in nodes:
        fields(node, {"name", "rect"}, {"type", "style", "component", "parent", "show", "text",
                                       "bind", "action", "enable"},
               "memo.objects item")
        name, rect = node["name"], node["rect"]
        if not isinstance(name, str) or not NAME.fullmatch(name) or name in by_name:
            raise ValueError(f"memo.objects: invalid or duplicate name {name}")
        label = f"memo.objects.{name}"
        if "component" in node:
            component_name = node["component"]
            if "type" in node or not isinstance(component_name, str) or component_name not in components:
                raise ValueError(f"{label}: expected a known component as the object type")
            component = components[component_name]
            kind, defaults = component["type"], component["style"]
        else:
            kind, defaults = node.get("type"), {}
            if kind not in KINDS or "style" not in node:
                raise ValueError(f"{label}: expected an object type and style")
        if "style" in node:
            style_name = node["style"]
            if not isinstance(style_name, str) or style_name not in styles:
                raise ValueError(f"{label}: unknown page style")
            defaults = {**defaults, **styles[style_name]}
        style = resolved_style(kind, defaults)
        if not isinstance(rect, list) or len(rect) != 4 or any(type(n) is not int for n in rect):
            raise ValueError(f"{label}.rect must be [x, y, width, height] in pixels")
        show = node.get("show", list(VIEWS))
        if (not isinstance(show, list) or not show or any(view not in VIEWS for view in show)
                or len(set(show)) != len(show)):
            raise ValueError(f"{label}.show: invalid or repeated view")
        parent_name = node.get("parent")
        parent_index, parent_bounds = -1, (0, 0, width, height)
        if "parent" in node:
            if not isinstance(parent_name, str) or parent_name not in by_name:
                raise ValueError(f"{label}.parent must name an earlier panel")
            parent_index = by_name[parent_name]
            parent = items[parent_index]
            if parent["type"] != "panel" or not set(show) <= set(parent["show"]):
                raise ValueError(f"{label}.parent must be a panel visible in the same views")
            parent_bounds = parent["bounds"]
        # LVGL draws each subtree before the next sibling. Use the same order on canvas.
        if parent_index not in parents:
            raise ValueError(f"{label}: children must follow their parent before the next sibling")
        while parents[-1] != parent_index:
            parents.pop()
        if kind == "panel":
            parents.append(len(items))
        x, y, w, h = rect
        px, py, pw, ph = parent_bounds
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > pw or y + h > ph:
            raise ValueError(f"{label}.rect exceeds its parent")
        left, top = px + x, py + y
        if (max(abs(left - center_x), abs(left + w - center_x)) ** 2
                + max(abs(top - center_y), abs(top + h - center_y)) ** 2 > min(center_x, center_y) ** 2):
            raise ValueError(f"{label}.rect exceeds the round display")

        if style["radius"] * 2 > min(w, h):
            raise ValueError(f"{label}: radius exceeds half the short edge")
        if kind != "panel" and "font" not in style:
            raise ValueError(f"{label}: text objects need a font")
        if kind != "panel" and style["line_height"] > h:
            raise ValueError(f"{label}: the font line exceeds the object height")
        bind, text = node.get("bind", "none"), node.get("text", "")
        action, enable = node.get("action", "none"), node.get("enable", "always")
        if "text" in node:
            label_text(text, f"{label}.text")
        valid_content = {
            "panel": bind == "none" and not text,
            "label": (bool(text) and bind == "none") or (not text and bind in ("counter", "status")),
            "scroll_text": not text and bind == "note",
            "button": bool(text) and bind == "none",
        }
        if not valid_content[kind]:
            raise ValueError(f"{label}: text or binding is incompatible with {kind}")
        if kind == "button":
            if (not isinstance(action, str) or action not in ACTION_CONDITIONS
                    or enable != ACTION_CONDITIONS[action]):
                raise ValueError(f"{label}: invalid action or enable condition")
        elif "action" in node or "enable" in node:
            raise ValueError(f"{label}: only buttons accept actions or enable conditions")
        if kind in ("button", "scroll_text"):
            for other in items:
                if other["type"] not in ("button", "scroll_text") or not set(show).intersection(other["show"]):
                    continue
                ox, oy, ow, oh = other["bounds"]
                if max(left, ox) < min(left + w, ox + ow) and max(top, oy) < min(top + h, oy + oh):
                    raise ValueError(f"{label}: touch region overlaps {other['name']}")
        by_name[name] = len(items)
        items.append({
            "name": name, "type": kind, "parent": parent_index, "rect": rect, "bounds": [left, top, w, h],
            "style": style, "show": show, "text": text, "bind": bind, "action": action, "enable": enable,
        })
    for view in ("single", "browse", "confirm", "deleting"):
        if sum(item["bind"] == "note" and view in item["show"] for item in items) != 1:
            raise ValueError(f"memo.objects: {view} needs one note binding")
    for view, actions in (
        ("single", ("request_delete",)),
        ("browse", ("previous", "next", "request_delete")),
        ("confirm", ("cancel_delete", "submit_delete")),
    ):
        for action in actions:
            if sum(item["action"] == action and view in item["show"] for item in items) != 1:
                raise ValueError(f"memo.objects: {view} needs one {action} action")
    return {"background_color": background, "messages": messages, "objects": items}


def enum_value(value):
    return "".join(word.capitalize() for word in value.split("_"))


def header_lines(scene):
    def enum(name, names, *, flags=False):
        values = [f"{enum_value(item)} = {1 << i}" if flags else enum_value(item)
                  for i, item in enumerate(names)]
        return f"enum class {name} {{ {', '.join(values)} }};"

    def color(value):
        return "0x" + value[1:] if value else "0"

    fonts = tuple(dict.fromkeys(node["style"]["font"] for node in scene["objects"] if "font" in node["style"]))
    yield ""
    yield "// Static memo scene from the same compiled objects as the browser preview."
    yield "#define DESKBOT_DISPLAY_MEMO_FONTS(USE) " + " ".join(f"USE({font})" for font in fonts)
    yield "#ifdef __cplusplus"
    yield "namespace deskbot_memo::scene {"
    yield enum("Kind", KINDS)
    yield enum("View", VIEWS, flags=True)
    yield enum("Binding", BINDINGS)
    yield enum("Action", ("none", *ACTION_CONDITIONS))
    yield enum("Condition", CONDITIONS)
    yield "struct Rect { int x, y, w, h; };"
    yield "struct Style {"
    yield "    unsigned fill, foreground, scrollbar_color;"
    yield "    bool opaque, centered, vertically_centered;"
    yield "    unsigned char font, radius, line_space, letter_space, pressed_opacity, disabled_opacity, scrollbar_width;"
    yield "};"
    yield "struct Widget {"
    yield "    Kind kind;"
    yield "    int parent;"
    yield "    Rect rect;"
    yield "    Style style;"
    yield "    unsigned views;"
    yield "    const char* text;"
    yield "    Binding binding;"
    yield "    Action action;"
    yield "    Condition enable;"
    yield "};"
    yield f"inline constexpr unsigned background = {color(scene['background_color'])};"
    for key, value in scene["messages"].items():
        yield f"inline constexpr char {key}[] = {json.dumps(value)};"
    yield "inline constexpr Widget widgets[] = {"
    for node in scene["objects"]:
        style = node["style"]
        views = sum(1 << VIEWS.index(view) for view in node["show"])
        rect = ", ".join(map(str, node["rect"]))
        values = [
            color(style["fill"]), color(style["foreground"]), color(style["scrollbar_color"]),
            str(style["fill"] is not None).lower(), str(style["align"] == "center").lower(),
            str(style["vertical_align"] == "center").lower(),
            str(fonts.index(style["font"])) if "font" in style else "0",
            *(str(style[key]) for key in ("radius", "line_space", "letter_space", "pressed_opacity",
                                           "disabled_opacity", "scrollbar_width")),
        ]
        yield f"    // {node['name']}"
        yield f"    {{Kind::{enum_value(node['type'])}, {node['parent']}, {{{rect}}},"
        yield f"     {{{', '.join(values)}}}, {views}, {json.dumps(node['text'])},"
        yield (f"     Binding::{enum_value(node['bind'])}, Action::{enum_value(node['action'])},"
               f" Condition::{enum_value(node['enable'])}}},")
    yield "};"
    yield "}  // namespace deskbot_memo::scene"
    yield "#endif  // __cplusplus"
