"""Compile the complete real-time face contract into its production table."""
import argparse
import hashlib
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "assets/procedural-face/motion.json"
OUTPUT = ROOT / "firmware/body/main/boards/esp_vocat/studio_procedural_motion.h"
FIELDS = ("x", "y", "w", "h", "radius", "tilt", "px", "py", "pw", "ph", "pupilArc")
FEATURES = ("x", "y", "angle", "width", "height", "curl", "grin", "blush", "tear", "heart",
            "prop", "propX", "propY", "propAngle", "propBeat", "fang", "whiskerL", "whiskerR")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate motion field: {key}")
        result[key] = value
    return result


def coordinate(value):
    return type(value) in (int, float) and -360 <= value <= 360


def validate(data):
    """Check the declarative contract before producing any C++ source."""
    fields = {"schema", "source", "screen", "lifecycle", "semanticOrder", "aliases", "clips"}
    character = isinstance(data, dict) and data.get("character") in ("vampire", "cowboy")
    if character:
        fields.add("character")
    if (not isinstance(data, dict) or data.get("schema") != "deskbot.procedural_motion/v3"
            or set(data) != fields
            or data.get("screen") != {"width": 360, "height": 360}
            or not isinstance(data.get("source"), str) or not data["source"].strip()):
            raise ValueError("expected a complete procedural_motion/v3 contract for the 360 × 360 screen")
    clips, aliases, lifecycle = data["clips"], data["aliases"], data["lifecycle"]
    order = data["semanticOrder"]
    if (not isinstance(clips, dict) or not isinstance(aliases, dict) or not isinstance(order, list)
            or not all(isinstance(name, str) and re.fullmatch(r"[a-z][a-z0-9_]*", name) for name in order)
            or not order or order[0] != "idle" or len(order) != len(set(order))
            or set(clips) & set(aliases) or set(clips) | set(aliases) != set(order)):
        raise ValueError("every semantic must name one clip or one alias")
    # The wire vocabulary belongs to the role graph. The player's index order is independent.
    role = (OUTPUT.parent / "studio_role_graph.h").read_text(encoding="utf-8")
    names = re.search(r"kSemanticNames\[kSemantics\] = \{([^}]+)\}", role)
    if not names or set(order) != set(re.findall(r'"([a-z_]+)"', names[1])):
        raise ValueError("motion vocabulary differs from the role graph")
    for name, target in aliases.items():
        if not isinstance(name, str) or not isinstance(target, str) or target not in clips:
            raise ValueError(f"{name}: aliases must resolve directly to a clip")
    if aliases.get("neutral") != "idle" or aliases.get("sleepy") != "tried":
        raise ValueError("neutral and sleepy must keep their existing clip assignments")
    required = {"transitionMs", "idle", "returnTo", "cancelTo", "continuous", "gaze"}
    if (not isinstance(lifecycle, dict) or set(lifecycle) != required
            or type(lifecycle["transitionMs"]) is not int or not 0 < lifecycle["transitionMs"] <= 60000
            or "idle" not in clips or any(lifecycle[key] != "idle" for key in ("idle", "returnTo", "cancelTo"))
            or any(not isinstance(names, list) or not all(isinstance(n, str) for n in names) or len(names) != len(set(names))
                   or any(name not in order for name in names)
                   for names in (lifecycle["continuous"], lifecycle["gaze"]))):
        raise ValueError("transition, return, continuous playback or gaze rules are incomplete")
    if (not {"idle", "listening", "thinking", "sleepy"} <= set(lifecycle["continuous"])
            or "tried" in lifecycle["continuous"] or set(lifecycle["gaze"]) != {"idle", "listening"}):
        raise ValueError("expected continuous listening, sleepy loop and one-shot tired")
    for name, clip in clips.items():
        if (not isinstance(clip, dict) or set(clip) != {"keys", "loop", "mirror", "shapeLead", "pupilLead"}
                or clip["loop"] is not (name in ("idle", "listening")) or type(clip["mirror"]) is not bool
                or not all(coordinate(clip[key]) and 0 <= clip[key] <= 1
                           for key in ("shapeLead", "pupilLead"))
                or not isinstance(clip["keys"], list) or len(clip["keys"]) < 2):
            raise ValueError(f"{name}: invalid motion settings")
        previous = -1
        for item in clip["keys"]:
            if (not isinstance(item, list) or len(item) != 2 or type(item[0]) is not int
                    or not previous < item[0] <= 0xffffffff - lifecycle["transitionMs"]
                    or previous < 0 and item[0] != 0):
                raise ValueError(f"{name}: timestamps must increase from 0 ms")
            previous, pose = item
            required_pose = {"eyes", "color", "eyeColor", "accent"}
            if character:
                required_pose.add("features")
                f = pose.get("features") if isinstance(pose, dict) else None
                if (not isinstance(f, dict) or set(f) != set(FEATURES)
                        or not all(coordinate(v) for v in f.values())
                        or min(f["width"], f["height"]) <= 0
                        or not all(0 <= f[k] <= 1 for k in ("grin", "blush", "tear", "heart", "prop", "fang"))
                        or not all(0 <= f[k] <= 360 for k in ("propX", "propY"))
                        or not -1 <= f["propBeat"] <= 1):
                    raise ValueError(f"{name} at {previous} ms: invalid character features")
            if (not isinstance(pose, dict) or set(pose) != required_pose
                    or not coordinate(pose["accent"]) or not 0 <= pose["accent"] <= 1
                    or any(not isinstance(pose[field], list) or len(pose[field]) != 3
                           or not all(coordinate(channel) and 0 <= channel <= 255 for channel in pose[field])
                           for field in ("color", "eyeColor"))
                    or not isinstance(pose["eyes"], list) or len(pose["eyes"]) != 2):
                raise ValueError(f"{name} at {previous} ms: expected two eyes, background RGB, eye RGB and accent")
            for eye in pose["eyes"]:
                if (not isinstance(eye, dict) or set(eye) != set(FIELDS)
                        or not all(coordinate(eye[key]) for key in FIELDS)
                        or min(eye[key] for key in ("w", "h", "pw", "ph")) <= 0 or eye["radius"] < 0):
                    raise ValueError(f"{name} at {previous} ms: invalid eye")


def mirrored(pose):
    flipped = not pose.get("mirrored", False)
    if "features" in pose:
        f = pose["features"]
        pose = {**pose, "features": {**f, "x": 360 - f["x"], "angle": -f["angle"],
                                     "propX": 360 - f["propX"], "propAngle": -f["propAngle"],
                                     "whiskerL": f["whiskerR"], "whiskerR": f["whiskerL"]}}
    result = {**pose, "eyes": [{**eye, "x": 360 - eye["x"], "tilt": -eye["tilt"], "px": -eye["px"]}
                               for eye in reversed(pose["eyes"])]}
    if flipped:
        result["mirrored"] = True
    else:
        result.pop("mirrored", None)
    return result


def generate(data):
    validate(data)
    clips, aliases, lifecycle = data["clips"], data["aliases"], data["lifecycle"]

    def number(value):
        text = format(value, ".7g")
        return text + ("f" if "." in text or "e" in text else ".0f")

    def packed(pose):
        eyes = ",".join("{" + ",".join(number(eye[key]) for key in FIELDS) + "}"
                        for eye in pose["eyes"])
        color = ",".join(number(value) for value in pose["color"])
        red, green, blue = (int(value) for value in pose["eyeColor"])
        eye_color = (red << 16) | (green << 8) | blue
        extra = ""
        if "features" in pose:
            extra = ",{" + ",".join(number(pose["features"][key]) for key in FEATURES) + "}"
        return "{{" + eyes + "},{" + color + "},0x" + format(eye_color, "06x") + "u," + number(pose["accent"]) + "," + str(pose.get("mirrored", False)).lower() + extra + "}"

    lines = ["// Generated by scripts/build-procedural-face.py from assets/procedural-face/motion.json.",
             "#pragma once", "#ifndef DESKBOT_PROCEDURAL_MOTION_INCLUDED",
             "#define DESKBOT_PROCEDURAL_MOTION_INCLUDED", "namespace deskbot_face {",
             "struct ProceduralKey { uint32_t ms; ProceduralPose pose; };",
             "struct ProceduralClip { const ProceduralKey* keys; unsigned count; bool loop; float shape_lead, pupil_lead; };"]
    if "character" in data:
        lines[0] = f"// Generated from assets/procedural-face/themes/{data['character']}.json"
        lines.insert(4, f"#define DESKBOT_IS_VAMPIRE {int(data['character'] == 'vampire')}")
        lines.insert(5, f'#define DESKBOT_CHARACTER_ID "deskbot.{data["character"]}"')
    for name, clip in clips.items():
        lines.append(f"inline constexpr ProceduralKey motion_{name}[] = {{")
        lines.extend("    {" + str(ms) + "," + packed(mirrored(pose) if clip["mirror"] else pose) + "},"
                     for ms, pose in clip["keys"])
        lines.append("};")
    lines.append("inline constexpr const char* kProceduralSemanticNames[] = {")
    lines.extend(f'    "{name}",' for name in data["semanticOrder"])
    lines.append("};")
    lines.append("inline constexpr unsigned kProceduralSemanticCount = sizeof(kProceduralSemanticNames) / sizeof(kProceduralSemanticNames[0]);")
    lines.append("inline unsigned FindProceduralSemantic(const char* name) {")
    lines.append("    if (!name) return kProceduralSemanticCount;")
    lines.append("    for (unsigned i = 0; i < kProceduralSemanticCount; ++i) if (!std::strcmp(name, kProceduralSemanticNames[i])) return i;")
    lines.extend(["    return kProceduralSemanticCount;", "}"])
    lines.append(f'inline constexpr uint32_t kProceduralTransitionMs = {lifecycle["transitionMs"]};')
    for field, key in (("IdleSemantic", "idle"), ("ReturnSemantic", "returnTo"), ("CancelSemantic", "cancelTo")):
        lines.append(f'inline constexpr const char* kProcedural{field} = "{lifecycle[key]}";')
    for function, values in (("ProceduralContinuous", lifecycle["continuous"]),
                             ("ProceduralAcceptsGaze", lifecycle["gaze"])):
        condition = " || ".join(f'id == {data["semanticOrder"].index(name)}' for name in values)
        lines.extend([f"inline bool {function}(unsigned id) {{", f"    return {condition};", "}"])
    lines.append("inline const ProceduralClip* FindProceduralClip(const char* name) {")
    for name, clip in clips.items():
        matches = [name, *(alias for alias, target in aliases.items() if target == name)]
        condition = " || ".join(f'!std::strcmp(name,"{value}")' for value in matches)
        lines.extend([f"    if ({condition}) {{",
                      f"        static constexpr ProceduralClip clip{{motion_{name}, sizeof(motion_{name})/sizeof(ProceduralKey), {str(clip['loop']).lower()}, {number(clip['shapeLead'])}, {number(clip['pupilLead'])}}};",
                      "        return &clip;", "    }"])
    lines.extend(["    return nullptr;", "}", "}  // namespace deskbot_face",
                  "#endif  // DESKBOT_PROCEDURAL_MOTION_INCLUDED"])
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the generated header without rewriting it")
    parser.add_argument("--input", type=Path, default=DATA, help="check a draft without changing the project source")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="write the table to an alternate build path")
    parser.add_argument("--summary-json", type=Path, help="write the generation inputs and output summary as JSON")
    args = parser.parse_args()
    if args.input.resolve() != DATA.resolve() and args.output.resolve() == OUTPUT.resolve() and not args.check:
        parser.error("use an alternate --output when compiling a draft")
    source = args.input.read_bytes()
    try:
        data = json.loads(source, object_pairs_hook=unique_object)
        generated = generate(data)
    except (ValueError, TypeError) as error:
        parser.error(str(error))
    if args.check:
        if not args.output.is_file() or args.output.read_text(encoding="utf-8") != generated:
            parser.error("motion header is stale; run python scripts/build-procedural-face.py")
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(generated, encoding="utf-8", newline="\n")

    def relative(path):
        resolved = path.resolve()
        return resolved.relative_to(ROOT).as_posix() if resolved.is_relative_to(ROOT) else resolved.name

    output_bytes = generated.encode("utf-8")
    semantic = json.dumps(data["semanticOrder"], separators=(",", ":")).encode()
    summary = {
        "schema": "deskbot.procedural_face_generation/v1",
        "motion_schema": data["schema"],
        **({"character": data["character"], "character_id": f"deskbot.{data['character']}"}
           if "character" in data else {}),
        "performances": len(data["clips"]), "semantic_count": len(data["semanticOrder"]),
        "sparse_poses": sum(len(clip["keys"]) for clip in data["clips"].values()),
        "aliases": len(data["aliases"]), "transition_ms": data["lifecycle"]["transitionMs"],
        "semantic_sha256": hashlib.sha256(semantic).hexdigest(),
        "input": {"path": relative(args.input), "bytes": len(source), "sha256": hashlib.sha256(source).hexdigest()},
        "generator": {"path": relative(Path(__file__)), "sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
        "output": {"path": relative(args.output), "bytes": len(output_bytes), "sha256": hashlib.sha256(output_bytes).hexdigest()},
    }
    if args.summary_json:
        args.summary_json.parent.mkdir(parents=True, exist_ok=True)
        args.summary_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                     encoding="utf-8", newline="\n")
    else:
        print(f'{summary["performances"]} performances, {summary["semantic_count"]} semantics, '
              f'{summary["sparse_poses"]} sparse poses, {summary["aliases"]} aliases')


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as error:
        print(f"procedural-face: {error}", file=sys.stderr)
        raise SystemExit(1)
