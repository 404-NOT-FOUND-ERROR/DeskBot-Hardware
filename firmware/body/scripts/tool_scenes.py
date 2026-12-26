"""Compile round-tool geometry and event bindings for LVGL and the browser."""

import ast
import json
import re


NAME = re.compile(r"[a-z][a-z_0-9]*")
HANDLER = re.compile(r"[A-Z][A-Za-z0-9]*")
EVENTS = {"all": "LV_EVENT_ALL", "short_clicked": "LV_EVENT_SHORT_CLICKED", "clicked": "LV_EVENT_CLICKED"}
KINDS = {"label", "image", "button", "touch", "bar", "panel"}
STATES = {"ready": 0, "running": 1, "paused": 2, "done": 3}
OBJECTS = {
    "sip": "title count unit undo add",
    "memo": "list empty detail cancel remove",
    "clock": "left colon right status",
    "timer": "ring readout mode_left mode_right run reset",
    "alarm": "ring hour minute mode_left mode_right toggle",
    "reminder": "dismiss snooze",
    "woodfish": "title body mallet strike count caption",
    "shell_home": "title figure role intro recognition",
    "shell_live": "title score state progress readings axes home archive",
    "shell_archive": "title current_head previous_head current_name previous_name status recognition "
                     "x_head current_x previous_x y_head current_y previous_y z_head current_z previous_z",
}
MEMO_BUTTON_HANDLERS = {"cancel": "CancelDelete", "remove": "ConfirmDelete"}
SIP_HANDLERS = {"undo": "UndoCup", "add": "AddCup"}
HANDLERS = {
    "sip": set(SIP_HANDLERS.values()),
    "memo": set(MEMO_BUTTON_HANDLERS.values()),
    "timer": {"Adjust", "Mode", "Control"}, "alarm": {"Adjust", "Repeat", "Toggle"},
    "reminder": {"Stop", "Snooze"}, "woodfish": {"HandleTap"},
    "shell_home": {"OpenLive"}, "shell_live": {"OpenHome", "OpenArchive"},
    "shell_archive": {"OpenLive"}, "clock": set(),
}


def object_type(scene, name):
    if scene == "sip":
        return "button" if name in SIP_HANDLERS else "label"
    if scene == "memo":
        if name == "list":
            return "panel"
        return "button" if name in MEMO_BUTTON_HANDLERS else "label"
    if scene == "clock":
        return "label"
    if scene in ("timer", "alarm"):
        return "touch" if name in ("ring", "readout", "hour", "minute") else "button"
    if scene == "reminder":
        return "button"
    if scene == "woodfish":
        return "touch" if name == "strike" else "image" if name in ("body", "mallet") else "label"
    if name in ("recognition", "home", "archive"):
        return "button"
    return "image" if name == "figure" else "bar" if name == "progress" else "label"


def fields(value, required, optional, label):
    if not isinstance(value, dict) or required - value.keys() or value.keys() - required - optional:
        raise ValueError(f"{label}: invalid fields")


def coordinate(value, layout):
    """Allow integer arithmetic over named layout tokens, with no Python execution."""
    if type(value) is int:
        return value
    if not isinstance(value, str) or len(value) > 180:
        raise ValueError("scene coordinate must be an integer or layout expression")

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) <= 360:
            return node.value
        if isinstance(node, ast.Name):
            if node.id in ("screen", "tool_ui"):
                return layout[node.id]
            if node.id in ("clock", "woodfish", "shell_face", "memo_face"):
                return layout["tool_ui"][node.id]
        if isinstance(node, ast.Attribute):
            parent = visit(node.value)
            if isinstance(parent, dict) and type(parent.get(node.attr)) is int:
                return parent[node.attr]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            operand = visit(node.operand)
            if type(operand) is int:
                return -operand
        if isinstance(node, ast.BinOp):
            left, right = visit(node.left), visit(node.right)
            if type(left) is int and type(right) is int:
                if isinstance(node.op, ast.Add):
                    return left + right
                if isinstance(node.op, ast.Sub):
                    return left - right
                if isinstance(node.op, ast.Mult):
                    return left * right
                if isinstance(node.op, ast.FloorDiv) and right > 0:
                    return left // right
        raise ValueError(f"unsupported scene coordinate: {value}")

    try:
        result = visit(ast.parse(value, mode="eval").body)
    except (SyntaxError, RecursionError) as error:
        raise ValueError(f"invalid scene coordinate: {value}") from error
    if type(result) is not int:
        raise ValueError(f"scene coordinate must resolve to an integer: {value}")
    return result


def compile_scenes(layout):
    scenes = layout["tool_scenes"]
    components = layout.get("shared", {}).get("components", {})
    fields(scenes, OBJECTS.keys(), set(), "tool_scenes")
    result = {}
    for scene, objects in scenes.items():
        if not isinstance(objects, dict) or not objects:
            raise ValueError(f"{scene}: expected named objects")
        fields(objects, set(OBJECTS[scene].split()), set(), scene)
        compiled = {}
        for name, spec in objects.items():
            if not NAME.fullmatch(name):
                raise ValueError(f"{scene}: invalid object ID")
            fields(spec, {"type", "rect"},
                   {"text", "bind", "event", "show", "next", "primary", "component"}, name)
            if (not isinstance(spec["type"], str) or spec["type"] not in KINDS or
                    not isinstance(spec["rect"], list) or len(spec["rect"]) != 4):
                raise ValueError(f"{scene}.{name}: invalid type or rectangle")
            if spec["type"] != object_type(scene, name):
                raise ValueError(f"{scene}.{name}: type differs from the registered widget")
            if (spec["type"] in ("button", "touch")) != ("event" in spec):
                raise ValueError(f"{scene}.{name}: interactive widgets require an event")
            if "show" in spec and (scene != "timer" or name not in ("ring", "readout", "reset")):
                raise ValueError(f"{scene}.{name}: visibility is controlled by its page")
            if "primary" in spec and spec["type"] != "button":
                raise ValueError(f"{scene}.{name}: primary style requires a button")
            rect = [coordinate(value, layout) for value in spec["rect"]]
            x, y, width, height = rect
            if min(x, y) < 0 or min(width, height) <= 0 or x + width > 360 or y + height > 360:
                raise ValueError(f"{scene}.{name}: rectangle exceeds screen")
            for key in ("text", "bind", "next"):
                if key in spec and (not isinstance(spec[key], str) or len(spec[key]) > 64):
                    raise ValueError(f"{scene}.{name}: invalid {key}")
            if "show" in spec and (not isinstance(spec["show"], list) or not spec["show"] or
                                   any(not isinstance(item, str) or item not in STATES for item in spec["show"])):
                raise ValueError(f"{scene}.{name}: invalid visibility states")
            if "primary" in spec and type(spec["primary"]) is not bool:
                raise ValueError(f"{scene}.{name}: invalid primary style")
            pressed_opacity = 255
            component_name = None
            if spec["type"] == "button":
                component_name = spec.get("component", "pill_button")
                if not isinstance(component_name, str):
                    raise ValueError(f"{scene}.{name}: expected a button component name")
                component = components.get(component_name) if isinstance(components, dict) else None
                if not isinstance(component, dict) or component.get("type") != "button":
                    raise ValueError(f"{scene}.{name}: expected a registered button component")
                style = component.get("style")
                if not isinstance(style, dict):
                    raise ValueError(f"{scene}.{name}: expected a button style")
                pressed_opacity = style.get("pressed_opacity", 178)
                if type(pressed_opacity) is not int or not 0 <= pressed_opacity <= 255:
                    raise ValueError(f"{scene}.{name}: invalid pressed opacity")
            elif "component" in spec:
                raise ValueError(f"{scene}.{name}: only buttons use a shared component")
            if "event" in spec:
                event = spec["event"]
                fields(event, {"handler", "code", "user"}, set(), f"{scene}.{name}.event")
                if (not isinstance(event["handler"], str) or not HANDLER.fullmatch(event["handler"]) or
                        event["handler"] not in HANDLERS[scene] or not isinstance(event["code"], str) or
                        event["code"] not in EVENTS or
                        event["user"] not in ("none", "page")):
                    raise ValueError(f"{scene}.{name}: invalid event binding")
                if event["handler"].startswith("Open"):
                    destination = {"OpenHome": "shell_home", "OpenLive": "shell_live", "OpenArchive": "shell_archive"}
                    if spec.get("next") != destination[event["handler"]]:
                        raise ValueError(f"{scene}.{name}: destination differs from event handler")
                if scene == "sip" and event != {
                    "handler": SIP_HANDLERS[name], "code": "all", "user": "none",
                }:
                    raise ValueError(f"{scene}.{name}: invalid cup event")
                if scene == "memo" and event != {
                    "handler": MEMO_BUTTON_HANDLERS[name], "code": "clicked", "user": "none",
                }:
                    raise ValueError(f"{scene}.{name}: invalid confirmation event")
            compiled[name] = {**spec, "component": component_name,
                              "pressed_opacity": pressed_opacity, "rect": rect}
        result[scene] = compiled
    for scene, objects in result.items():
        for spec in objects.values():
            if "next" in spec and spec["next"] not in result:
                raise ValueError(f"{scene}: unknown destination scene")
    return result


def cpp_name(scene, name):
    return "k" + "".join(part.title() for part in (scene + "_" + name).split("_"))


def header(layout):
    lines = ["namespace deskbot_tool_scene {",
             "struct Object { int x, y, w, h; const char* text; bool primary; unsigned char states, pressed_opacity; };",
             "constexpr bool Active(const Object& spec, unsigned state) { return state < 4 && (spec.states & (1u << state)); }"]
    bindings = []
    for scene, objects in compile_scenes(layout).items():
        for name, spec in objects.items():
            rect = ", ".join(map(str, spec["rect"]))
            text = json.dumps(spec.get("text", ""), ensure_ascii=True)
            primary = str(spec.get("primary", False)).lower()
            states = sum(1 << STATES[state] for state in set(spec.get("show", STATES)))
            lines.append(f"inline constexpr Object {cpp_name(scene, name)} = "
                         f"{{{rect}, {text}, {primary}, {states}, {spec['pressed_opacity']}}};")
            if "event" in spec:
                event = spec["event"]
                user = "(page)" if event["user"] == "page" else "nullptr"
                macro = f"DESKBOT_BIND_{scene.upper()}_{name.upper()}"
                bindings.append(f"#define {macro}(object, page) lv_obj_add_event_cb((object), "
                                f"{event['handler']}, {EVENTS[event['code']]}, {user})")
    return "\n".join([*lines, "}  // namespace deskbot_tool_scene", *bindings])
