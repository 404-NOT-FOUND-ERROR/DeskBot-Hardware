#!/usr/bin/env python3
"""Create character-specific realtime motion contracts for the DeskBot face."""
from __future__ import annotations
import argparse
import json
from character_scores import direct
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"assets/procedural-face/motion.json"
THEMES={
 "vampire":{"source":"DeskBot · Crimson Night / Vampire character study","colors":{
  "idle":(255,48,76),"listening":(255,76,104),"happy":(255,52,74),"surprised":(255,24,47),
  "thinking":(196,54,255),"tried":(164,42,105),"sad":(126,45,125),"embarrassed":(255,78,136),
  "winking":(255,95,115),"angry":(255,30,42),"relaxed":(224,54,111),"confident":(255,66,80),
  "look_around":(255,56,104),"confused":(178,42,143),"funny":(255,46,84),"loving":(242,72,160),
  "beat_swing":(255,42,74),"look_left":(255,58,102),"look_right":(255,58,102)}},
 "cowboy":{"source":"DeskBot · Dust Trail / Cowboy character study","colors":{
  "idle":(255,184,70),"listening":(255,214,116),"happy":(255,177,48),"surprised":(255,207,72),
  "thinking":(244,153,40),"tried":(185,112,48),"sad":(164,112,66),"embarrassed":(255,143,74),
  "winking":(255,201,78),"angry":(230,104,36),"relaxed":(255,193,87),"confident":(255,154,42),
  "look_around":(255,217,102),"confused":(219,137,42),"funny":(255,190,46),"loving":(255,170,94),
  "beat_swing":(255,204,64),"look_left":(255,189,63),"look_right":(255,189,63)}}}


def build(theme, output, base=BASE):
    data = json.loads(Path(base).read_text(encoding="utf8"))
    data.update(source=THEMES[theme]["source"], character=theme)
    direct(data, theme, THEMES[theme]["colors"])
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, ensure_ascii=False, indent=2)+"\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("theme", choices=sorted(THEMES))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--base", type=Path, default=BASE)
    args = parser.parse_args()
    build(args.theme, args.output, args.base)
