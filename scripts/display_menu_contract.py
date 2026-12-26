"""Expose the validated tool scenes and their shared component references."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

from firmware.body.scripts.display_menu_layout import HEADER, LAYOUT, parse_layout
from firmware.body.scripts.tool_scenes import compile_scenes
from scripts.build_log import ROOT


SCHEMA = "deskbot.display_scene_contract/v1"


def build_contract(layout_path: Path = LAYOUT, *, scene: str | None = None,
                   object_id: str | None = None) -> dict:
    layout_path = layout_path.resolve()
    raw = layout_path.read_bytes()
    layout = parse_layout(raw)
    scenes = compile_scenes(layout)
    if object_id is not None and scene is None:
        raise ValueError("--object requires --scene")
    if scene is not None and scene not in scenes:
        raise ValueError(f"unknown tool scene {scene!r}. Available: {', '.join(scenes)}")
    if object_id is not None and object_id not in scenes[scene]:
        raise ValueError(f"unknown object {scene}.{object_id}. Available: {', '.join(scenes[scene])}")

    selected = scenes
    if scene is not None:
        selected = {scene: scenes[scene] if object_id is None else {object_id: scenes[scene][object_id]}}
    uses = {}
    for scene_name, objects in scenes.items():
        for name, spec in objects.items():
            if component := spec["component"]:
                uses.setdefault(component, []).append(f"{scene_name}.{name}")
    components = {spec["component"] for objects in selected.values() for spec in objects.values()
                  if spec["component"] is not None}
    compiled = json.dumps(scenes, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "schema": SCHEMA,
        "source": (layout_path.relative_to(ROOT) if layout_path.is_relative_to(ROOT) else layout_path).as_posix(),
        "source_sha256": sha256(raw).hexdigest(),
        "compiled_sha256": sha256(compiled).hexdigest(),
        "screen": layout["screen"],
        "generated_header": HEADER,
        "scenes": selected,
        "components": {name: {**layout["shared"]["components"][name], "uses": uses[name]}
                       for name in sorted(components)},
    }
