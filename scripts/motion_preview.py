"""Read the actual compiled clips and compare movements across DeskBot releases."""
import hashlib
import json
import re
import runpy
from pathlib import Path

from protocol.expression_pipeline import LABELS
from scripts.build_log import ROOT

MOTION = ROOT / "assets/procedural-face/motion.json"
GENERATOR = ROOT / "scripts/build-procedural-face.py"
BOARD = ROOT / "firmware/body/main/boards/esp_vocat"
HEADER = BOARD / "studio_procedural_motion.h"
RENDERER = BOARD / "studio_procedural_face.inc"
CHARACTER_INPUTS = {"character_raster_sha256": "character_raster.inc",
                    "speech_adapter_sha256": "studio_voice_mouth.h"}
DRAW_SOURCE_PATHS = {
    "role_player": "main/boards/esp_vocat/studio_role_player.cc",
    "role_contract": "main/boards/esp_vocat/studio_role_player.h",
    "pose_contract": "main/boards/esp_vocat/studio_procedural_face.h",
    "pose_player": "main/boards/esp_vocat/studio_procedural_face.inc",
    "layered_face": "main/boards/esp_vocat/studio_layered_face.inc",
    "face_raster": "main/boards/esp_vocat/studio_face_raster.inc",
    "layered_runtime": "main/boards/esp_vocat/studio_layered_runtime.inc",
    "character_raster": "main/boards/esp_vocat/character_raster.inc",
}
EMOTE = ROOT / "firmware/body/main/display/emote_display.cc"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def motion_build_fingerprint(theme, source_path, generator_path, header_path, wasm_path, compiler_path):
    compiler = Path(compiler_path).resolve()
    return motion_export_fingerprint(theme, source_path, generator_path, header_path, wasm_path,
                                     {"path": compiler.name, "sha256": digest(compiler)})


def motion_export_fingerprint(theme, source_path, generator_path, header_path, wasm_path, compiler):
    """Bind one character's authored table, compiled player, and production draw path."""
    if theme not in ("cowboy", "vampire"):
        raise ValueError("unknown real-time character theme")

    def entry(path, logical_path=None):
        path = Path(path).resolve()
        if logical_path is None:
            try:
                label = path.relative_to(ROOT).as_posix()
            except ValueError:
                label = path.name
        else:
            label = logical_path
        return {"path": label, "sha256": digest(path)}

    renderer_sources = {key: entry(ROOT / "firmware/body" / path)
                        for key, path in DRAW_SOURCE_PATHS.items()}
    components = {
        "motion_source": entry(source_path),
        "action_table_generator": entry(generator_path),
        "compiled_action_table": entry(header_path, "compiled/studio_procedural_motion.h"),
        "production_render_sources": renderer_sources,
        "semantic_mapping": entry(EMOTE),
        "speech_adapter": entry(BOARD / "studio_voice_mouth.h"),
        "preview_driver": entry(ROOT / "scripts/face_wasm.cc"),
        "preview_builder": entry(ROOT / "scripts/build-preview-wasm.py"),
        "compiler": compiler,
        "preview_wasm": entry(wasm_path, f"preview/{theme}.wasm"),
    }
    material = {
        "schema": "deskbot.realtime_face_build_fingerprint/v1",
        "character": theme,
        "character_id": f"deskbot.{theme}",
        "components": components,
    }
    canonical = json.dumps(material, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {**material, "sha256": hashlib.sha256(canonical).hexdigest()}


def clip_index(header):
    """Read the generated C++ clip index so an older installation needs no source checkout."""
    text = header.read_text(encoding="utf-8")
    pairs = re.findall(r"inline constexpr ProceduralKey motion_(\w+)\[\] = \{(.*?)\n\};", text, re.S)
    bodies = dict(pairs)
    clips, aliases = {}, {}
    for condition, name, fields in re.findall(
            r"if \(([^\n]+)\) \{\s*static constexpr ProceduralClip clip\{motion_(\w+), ([^;]+)\};", text):
        matches = re.findall(r'std::strcmp\(name,"(\w+)"\)', condition)
        if not matches or name != matches[0] or name not in bodies:
            raise ValueError("实时动作表中的语义与关键帧不匹配")
        clips[name] = hashlib.sha256((bodies[name] + fields).encode()).hexdigest()
        aliases.update({key: name for key in matches[1:]})
    if not clips or len(clips) != len(pairs) or set(clips) & aliases.keys():
        raise ValueError("实时动作索引不完整")
    return dict(clips=clips, aliases=aliases)


def differences(before, after):
    a, b = before["clips"], after["clips"]
    aa, ab = before["aliases"], after["aliases"]
    return dict(added=sorted(b.keys() - a.keys()), removed=sorted(a.keys() - b.keys()),
                replaced=sorted(k for k in a.keys() & b.keys() if a[k] != b[k]),
                remapped=[dict(semantic=k, before=aa.get(k), after=ab.get(k))
                          for k in sorted(aa.keys() | ab.keys()) if aa.get(k) != ab.get(k)])


def motion_data():
    compiler = runpy.run_path(str(GENERATOR))
    doc = json.loads(MOTION.read_bytes(), object_pairs_hook=compiler["unique_object"])
    if compiler["generate"](doc).encode() != HEADER.read_bytes().replace(b"\r\n", b"\n"):
        raise ValueError("姿态表已变化，请运行 python scripts/build-procedural-face.py")
    actions = dict(re.findall(r'\{"([a-z_]+)",\s*VOCAT_BASE_CMD_SET_ACTION_(\w+)\}', EMOTE.read_text(encoding="utf-8")))
    names = set(doc["semanticOrder"])
    if names != LABELS.keys() or not actions or actions.keys() - names:
        raise ValueError("表情名、角色语义和底座动作需要对齐")
    return dict(data=doc, labels=LABELS, actions=actions, input_sha256=digest(MOTION), generator_sha256=digest(GENERATOR),
                header_sha256=digest(HEADER), renderer_sha256=digest(RENDERER),
                mapping_sha256=digest(EMOTE), index=clip_index(HEADER),
                **({"character": doc["character"], "character_id": f"deskbot.{doc['character']}",
                    "draw_source": {key: {"path": path, "sha256": digest(ROOT / "firmware/body" / path)}
                                    for key, path in DRAW_SOURCE_PATHS.items()}}
                   if "character" in doc else {}),
                **{key: digest(BOARD / name) for key, name in CHARACTER_INPUTS.items()})
