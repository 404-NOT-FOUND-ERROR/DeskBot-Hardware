"""Replay one isolated touch or voice-turn path from existing console signals."""

from __future__ import annotations

import re

from protocol.body_console_observation import STATES
from protocol.voice_gaze_turn import (
    UINT32, VoiceGazeObservation, observation_problem, summarize as summarize_voice_turn,
)


PRESS = re.compile(rb"Press down:([0-2])")
REACTION = re.compile(rb"Head touch response: ([a-z][a-z0-9_-]{0,63})")
TOUCH_WAKE = "Wake word detected: 我在摸你猫头".encode("utf-8")
SCENARIOS = ("head-touch", "touch-chat", "voice-turn")


class InteractionObservation(VoiceGazeObservation):
    def __init__(self, expected_app, **kwargs):
        super().__init__(expected_app, **kwargs)
        self.line_number = 0

    def _line(self, raw):
        self.line_number += 1
        super()._line(raw)

    def _parse_event(self, tag, message, tick):
        event = super()._parse_event(tag, message, tick)
        if tag == b"Touch":
            if press := PRESS.fullmatch(message):
                event = dict(kind="head_press", log_ms=tick, count_before=int(press[1]))
            elif reaction := REACTION.fullmatch(message):
                event = dict(kind="expression_dispatch", log_ms=tick, expression=reaction[1].decode("ascii"))
            elif message == b"Triple PRESS_DOWN detected!":
                event = dict(kind="head_gesture", log_ms=tick)
        elif tag == b"Application":
            if message.startswith(b"Wake word detected: "):
                event = dict(kind="voice_wake", log_ms=tick,
                             origin="head_touch" if message == TOUCH_WAKE else "other")
            elif message.startswith(b"STATE: "):
                state = message[7:].decode("ascii", errors="replace")
                if state in STATES:
                    event = dict(kind="application_state", log_ms=tick, state=state)
        if event is not None:
            event.update(line_number=self.line_number, clock="body")
        return event


def fact(events, missing_reason):
    return dict(status="observed" if events else "pending",
                reason="recorded" if events else missing_reason, events=list(events))


def ordered(first, last):
    return (first["line_number"] < last["line_number"]
            and ((last["log_ms"] - first["log_ms"]) & UINT32) < 0x80000000)


def _touch_steps(trace, scenario):
    presses = [event for event in trace if event["kind"] == "head_press"]
    gestures = [event for event in trace if event["kind"] == "head_gesture"]
    reactions = [event for event in trace if event["kind"] == "expression_dispatch"]
    wakes = [event for event in trace if event["kind"] == "voice_wake"]
    expected_presses = 1 if scenario == "head-touch" else 3
    expected_gestures = 0 if scenario == "head-touch" else 1
    broad = (len(presses) > expected_presses or len(gestures) > expected_gestures
             or len(reactions) > 1 or len(wakes) > expected_gestures)
    steps = {"isolated_trial": dict(status="inconclusive" if broad else "observed",
                                   reason="multiple_triggers" if broad else "single_trigger_window", events=[])}
    if broad:
        return steps
    press_match = len(presses) == expected_presses
    if press_match and scenario == "touch-chat":
        press_match = (len(gestures) == 1 and ordered(presses[0], presses[1])
                       and ordered(presses[1], presses[2]) and ordered(presses[-1], gestures[0])
                       and ((gestures[0]["log_ms"] - presses[0]["log_ms"]) & UINT32) <= 1500
                       and [row["count_before"] for row in presses[1:]] == [1, 2])
    steps["head_press"] = fact(presses if press_match else [], "touch_samples_missing_or_outside_window")
    if scenario == "head-touch":
        matched = (press_match and len(reactions) == 1
                   and ordered(presses[0], reactions[0]))
        steps["expression_dispatch"] = fact(reactions if matched else [], "expression_dispatch_missing")
        return steps

    steps["head_gesture"] = fact(gestures, "triple_touch_missing")
    wake = (wakes[0] if len(wakes) == len(gestures) == 1 and wakes[0]["origin"] == "head_touch"
            and ordered(gestures[0], wakes[0]) else None)
    steps["wake_request"] = fact([wake] if wake else [], "touch_wake_missing")
    states = [row for row in trace if row["kind"] == "application_state"
              and wake and row["line_number"] > wake["line_number"]]
    listening = states[:1] if states and states[0]["state"] == "listening" and ordered(wake, states[0]) else []
    steps["listening"] = fact(listening, "listening_after_touch_wake_missing")
    return steps


def _voice_steps(observation, side, base_lines):
    report = summarize_voice_turn(observation, side, base_lines=base_lines)
    path = report["eye_and_angle_api"]
    turns, calls = path["turns"], path["angle_calls"]
    broad = report["first_missing_step"] == "isolated_trial"
    steps = {"isolated_trial": dict(status="inconclusive" if broad else "observed",
                                   reason=report["reason"] if broad else "single_trigger_window", events=[])}
    if broad:
        return steps
    lateral = report["direction"]["status"] == "lateral" and report["reason"] not in ("opposite_side", "mixed_sides")
    steps["lateral_direction"] = fact(report["direction"]["tracker_outputs"] + turns if lateral else [],
                                      report["reason"])
    steps["eye_frame"] = fact([], "matching_eye_frame_missing")
    if len(turns) == 1:
        valid = turns[0]["lcd_to_api_ms"] is not None
        steps["eye_frame"] = dict(status="observed" if valid else "failed",
                                  reason="lcd_completed_before_angle_api" if valid else "lcd_fallback_or_invalid_order",
                                  events=turns)
    steps["angle_api"] = fact(calls if path["matching_angle_call"] else [], "matching_angle_call_missing")
    if len(turns) == 1 and turns[0]["api_result"] != "ESP_OK":
        steps["angle_api"].update(status="failed", reason="angle_api_error", events=turns + calls)
    base = report["base"]
    events = [{**row, "clock": "base"} for row in base.get("events", [])]
    consistent = base["status"] in ("target_receipt_consistent", "motor_completion_consistent")
    steps["base_receipt"] = fact([row for row in events if row["kind"] == "receipt"] if consistent else [],
                                 base["status"])
    steps["base_execution"] = fact([row for row in events if row["kind"] == "completion"]
                                   if base["status"] == "motor_completion_consistent" else [], base["status"])
    return steps


def summarize(observation, scenario, *, side=None, base_lines=None):
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown interaction scenario: {scenario}")
    if scenario == "voice-turn" and side not in ("left", "right"):
        raise ValueError("voice-turn replay requires --side left or right")
    if scenario != "voice-turn" and (side is not None or base_lines is not None):
        raise ValueError("--side and --base-log apply to voice-turn")
    reason = observation_problem(observation)
    steps = {"device_observation": dict(status="inconclusive" if reason else "observed",
                                       reason=reason or "device_app_and_boot_matched", events=[])}
    if reason:
        return steps
    steps.update(_voice_steps(observation, side, base_lines) if scenario == "voice-turn"
                 else _touch_steps(observation.trace, scenario))
    return steps
