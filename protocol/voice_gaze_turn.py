"""Report the first missing step in a single DeskBot voice-turn trial."""
from __future__ import annotations

import re

from protocol.body_console_observation import ANSI
from protocol.device_link import FRESH_MS
from protocol.studio_identity_observation import HELLO, IdentityObservation


LOG = re.compile(rb"^([IWE]) \(([0-9]{1,15})\) ([^:\r\n]+): (.*)$")
ANGLE = rb"(-?[0-9]{1,3}(?:\.[0-9]{1,2})?)"
DIRECTION = re.compile(rb"Estimated direction: " + ANGLE)
TURN = re.compile(rb"Voice turn: angle=" + ANGLE + rb" lcd_done_ms=([0-9]{1,10})"
                  rb" uart_ms=([0-9]{1,10}) result=([A-Za-z0-9_]+)")
ANGLE_CALL = re.compile(rb"Set echo base angle: (-?[0-9]{1,3})")
BASE_TARGET = re.compile(rb"Received target angle: ([0-9]{1,3}), current -?[0-9]+\.[0-9],"
                         rb" delta (-?[0-9]+\.[0-9])")
BASE_DONE = re.compile(rb"Base rotated to absolute angle: ([0-9]{1,3}) degrees")
BASE_REJECTION = (b"Ignoring motor command", b"Failed to acquire motor for angle command",
                  b"Angle delta ", b"Received angle ", b"Invalid data length for angle control")
SIDES = ("left", "right")
MAX_EVENTS = 64
UINT32 = 0xFFFFFFFF
ANGLE_CALL_LOG_WINDOW_MS = 1000


def _side(angle):
    if 0 <= angle <= 76:
        return "left"
    if 104 <= angle <= 180:
        return "right"
    return "center" if 76 < angle < 104 else "out_of_range"


def _turn(match, tick):
    completed, called = int(match[2]), int(match[3])
    # Both fields come from esp_timer_get_time() and are printed as uint32 ms.
    # The 250 ms firmware wait is for a frame, before the angle call is queued.
    delay = (called - completed) & UINT32
    return dict(kind="gaze_turn", log_ms=tick, angle=float(match[1]), lcd_done_ms=completed,
                angle_api_ms=called, api_result=match[4].decode("ascii"),
                lcd_to_api_ms=delay if 0 < completed <= UINT32 and called <= UINT32
                and delay < 0x80000000 else None)


class VoiceGazeObservation(IdentityObservation):
    """Read the bounded console stream and pin evidence to a single device boot."""

    def __init__(self, expected_app, **kwargs):
        super().__init__(**kwargs)
        self.expected_app = expected_app
        self.identity = None
        self.hello_log_ms = None
        self.problem = None
        self.trace = []
        self.unscoped_events = 0
        self.overflow = False

    def _line(self, raw):
        timeline, previous_hello = self.timeline, self.hello
        super()._line(raw)
        if self.identity and (self.timeline != timeline or self.identity_reason == "device_changed"):
            self.problem = "device_or_boot_changed"
        if self.problem:
            return

        line = ANSI.sub(b"", raw).rstrip(b"\r")
        if self.hello is not None and self.hello is not previous_hello:
            hello = self.hello
            self.identity = dict(device_id=hello["device_id"], boot_id=hello["boot_id"],
                                 app_elf_sha256=hello["firmware"]["app_elf_sha256"])
            if hello["firmware"]["app_elf_sha256"] != self.expected_app:
                self.problem = "unexpected_app"
                return
            self.hello_log_ms = int(HELLO.fullmatch(line)[1])
            return

        log = LOG.fullmatch(line)
        if not log or log[1] != b"I":
            return
        tick, tag, message = int(log[2]), log[3], log[4]
        event = self._parse_event(tag, message, tick)
        if event is None:
            return

        if (self.hello is None or ((tick - self.hello_log_ms) & UINT32) > FRESH_MS
                or self.clock() - self.hello_time > FRESH_MS / 1000):
            self.unscoped_events += 1
        elif len(self.trace) == MAX_EVENTS:
            self.overflow = True
        else:
            self.trace.append(event)

    def _parse_event(self, tag, message, tick):
        if tag == b"AudioAnalysis" and (turn := TURN.fullmatch(message)):
            return _turn(turn, tick)
        if tag == b"AudioAnalysis" and (direction := DIRECTION.fullmatch(message)):
            return dict(kind="tracker_output", log_ms=tick, angle=float(direction[1]))
        if tag == b"EchoBase" and (call := ANGLE_CALL.fullmatch(message)):
            return dict(kind="angle_call", log_ms=tick, angle=int(call[1]))
        return None


def observation_problem(observation):
    if observation.problem:
        return observation.problem
    if not observation.identity:
        return "hello_missing"
    if observation.overflow or observation.dropped_lines:
        return "capture_incomplete"
    if observation.unscoped_events or observation.clock() - observation.hello_time > FRESH_MS / 1000:
        return "events_outside_fresh_identity"
    return None


def _matching_angle_call(trace, turn, call):
    # The integer parameter truncates the float, while %.2f can round it up.
    log_gap = (turn["log_ms"] - call["log_ms"]) & UINT32
    return (trace.index(call) < trace.index(turn)
            and log_gap <= ANGLE_CALL_LOG_WINDOW_MS
            and 0 <= turn["angle"] - call["angle"] <= 1)


def _base_evidence(lines, matching_call):
    if lines is None:
        return {"status": "not_provided"}
    events = []
    for line_number, raw in enumerate(lines, start=1):
        line = ANSI.sub(b"", raw).rstrip(b"\r\n")
        if line.startswith(b"ESP-ROM:"):
            return {"status": "base_boot_in_trial", "events": events}
        log = LOG.fullmatch(line)
        if not log or log[3] != b"Control Serial":
            continue
        tick, message = int(log[2]), log[4]
        if log[1] == b"I" and (target := BASE_TARGET.fullmatch(message)):
            events.append(dict(kind="receipt", log_ms=tick, angle=int(target[1]), delta=float(target[2]),
                               line_number=line_number))
        elif log[1] == b"I" and (done := BASE_DONE.fullmatch(message)):
            events.append(dict(kind="completion", log_ms=tick, angle=int(done[1]), line_number=line_number))
        elif log[1] in (b"W", b"E") and message.startswith(BASE_REJECTION):
            events.append(dict(kind="warning", log_ms=tick, message=message.decode(errors="replace"),
                               line_number=line_number))
        if len(events) == MAX_EVENTS:
            return {"status": "base_log_too_broad", "events": events}

    # No turn ID crosses the UART. Only a single, isolated body call and
    # ordered C61 records corroborate a trial. The board clocks are independent.
    if matching_call is None:
        return {"status": "body_call_ambiguous", "events": events}
    angle = matching_call["angle"]
    if any(row["kind"] == "warning" for row in events):
        status = "base_warning"
    elif len(events) == 1 and events[0]["kind"] == "receipt" and events[0]["angle"] == angle:
        status = "target_receipt_consistent"
    elif (len(events) == 2 and events[0]["kind"] == "receipt" and events[1]["kind"] == "completion"
          and all(row["angle"] == angle for row in events)
          and ((events[1]["log_ms"] - events[0]["log_ms"]) & UINT32) < 0x80000000):
        status = "motor_completion_consistent"
    else:
        status = "base_evidence_unmatched" if events else "target_receipt_missing"
    return {"status": status, "events": events}


def _first_missing(observation, scenario, direction, sides, turns, calls, tracker,
                   matching_call, base, physical_status):
    if reason := observation_problem(observation):
        return "inconclusive", "device_observation", reason
    if not sides:
        return "pending", "lateral_direction", direction
    if scenario is None:
        return "pending", "labelled_side_trial", "speaker_position_unlabelled"
    if sides != {scenario}:
        return "pending", "lateral_direction", "mixed_sides" if scenario in sides else "opposite_side"
    if not turns:
        return "pending", "gaze_turn", "lateral_tracker_output_without_gaze_turn"
    if len(turns) != 1 or len(calls) > 1 or tracker:
        return "inconclusive", "isolated_trial", "multiple_direction_paths_or_angle_calls"
    turn = turns[0]
    if turn["lcd_to_api_ms"] is None:
        reason = "lcd_fallback" if turn["lcd_done_ms"] == 0 else "lcd_after_angle_api_or_invalid_time"
        return "failed", "eye_frame", reason
    if turn["api_result"] != "ESP_OK":
        return "failed", "angle_api", "angle_api_error"
    if matching_call is None:
        reason = "angle_call_unmatched" if calls else "angle_call_missing"
        return "pending", "angle_api", reason
    if physical_status == "failed":
        return "failed", "physical_observation", "physical_motion_or_order_failed"
    if base["status"] == "base_warning":
        return "pending", "base_execution", "base_logged_warning"
    if base["status"] == "target_receipt_consistent":
        return "pending", "base_execution", "motor_completion_missing"
    if base["status"] not in ("not_provided", "motor_completion_consistent"):
        return "pending", "base_receipt", base["status"]
    if physical_status == "passed":
        return "passed", None, "physical_motion_and_order_confirmed"
    return "pending", "physical_observation", "eye_and_base_motion_unverified"


def summarize(observation, scenario=None, *, base_lines=None, physical_status="pending", physical_note=""):
    if scenario is not None and scenario not in SIDES:
        raise ValueError("speaker side must be left or right")
    if physical_status not in ("pending", "passed", "failed"):
        raise ValueError("invalid physical observation status")
    if physical_status != "pending" and (not scenario or not physical_note.strip()):
        raise ValueError("physical observation requires the speaker side and a note")
    if base_lines is not None and not scenario:
        raise ValueError("C61 evidence requires the speaker side of the same trial")

    trace = observation.trace
    tracker = [row for row in trace if row["kind"] == "tracker_output"]
    turns = [row for row in trace if row["kind"] == "gaze_turn"]
    calls = [row for row in trace if row["kind"] == "angle_call"]
    angles = {_side(row["angle"]) for row in tracker + turns}
    sides = angles.intersection(SIDES)
    direction = ("lateral" if sides else "center_only" if "center" in angles else
                 "out_of_range" if angles else "no_direction_event")
    matching_call = (calls[0] if len(turns) == len(calls) == 1 and not tracker
                     and _matching_angle_call(trace, turns[0], calls[0]) else None)
    base = _base_evidence(base_lines, matching_call)
    result, stage, reason = _first_missing(observation, scenario, direction, sides, turns, calls,
                                          tracker, matching_call, base, physical_status)
    return {
        "schema": "deskbot.voice_gaze_turn_report/v1",
        "result": result,
        "first_missing_step": stage,
        "reason": reason,
        "identity": observation.identity,
        "speaker_side": scenario,
        "direction": {"status": direction, "tracker_outputs": tracker},
        "eye_and_angle_api": {"turns": turns, "angle_calls": calls,
                              "matching_angle_call": matching_call is not None},
        "base": base,
        "physical_observation": {"status": physical_status, "note": physical_note},
        "unscoped_events": observation.unscoped_events,
        "dropped_lines": observation.dropped_lines,
    }
