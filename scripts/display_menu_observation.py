"""Collect correlated display state and selected console events on the body USB port."""

from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
import importlib.util
import json
from math import ceil
from pathlib import Path
import re
import sys
import tempfile
from time import monotonic, sleep
from uuid import uuid4

from scripts.build_log import ROOT, new_run, write_json
from protocol.body_console_observation import ANSI
from protocol.device_link import HELLO_INTERVAL_MS
from protocol.display_clock_e3f9d3 import DISPLAY_ERRORS
from protocol.studio_display_query import DisplayQueryClient, SCHEMA as DISPLAY_SCHEMA
from protocol.studio_identity_observation import IdentityObservation
from protocol.studio_timing import REQUEST_TIMEOUT_MS
from protocol import studio_usb_session as session

spec = importlib.util.spec_from_file_location("deskbot_console", ROOT / "tools/observe-studio-body-e3a.py")
console = importlib.util.module_from_spec(spec)
spec.loader.exec_module(console)

LOG = re.compile(rb"^([IWE]) \(([0-9]{1,15})\) ([\w.:-]+): ([^\r\n]+)\r?$")
HEAP_FIELDS = ("internal_free", "internal_min", "dma_largest", "psram_free")
HEAP = re.compile(r"memory (?:req=(rq-[a-f0-9]{24}-[0-9]{1,10})|phase=([a-z][a-z-]{0,31})) "
                  + " ".join(field + r"=(\d{1,10})" for field in HEAP_FIELDS))
TOUCH_LOG = re.compile(r"(?:touch|action) ([a-z-]+) (released|started|cancelled) "
                       r"req=(touch-[a-f0-9]{32}) at_ms=(\d{1,16})")
PRESENT_LOG = re.compile(r"present action=([a-z-]+) req=(touch-[a-f0-9]{32}) page=([A-Z_]+) "
                         r"state=(completed|superseded|timed_out|transfer_failed) "
                         r"origin_us=(\d{1,16}) page_us=(\d{1,16}) first_us=(\d{1,16}) "
                         r"frame_us=(\d{1,16}) pixels=(\d{1,6}) blocks=(\d{1,4})"
                         r"(?: render_us=(\d{1,16}) convert_us=(\d{1,16}) submit_us=(\d{1,16}) "
                         r"swap_total_us=(\d{1,10}) lcd_total_us=(\d{1,10}))?")
LVGL_PHASES = ("render_queue_us", "first_draw_us", "swap_total_us", "lcd_total_us")
LCD_TAGS = {"lcd_panel.io.spi", "lcd_panel.io.i80", "st77916", "spi_master",
            "esp_lvgl:bridge_v9", "EmoteDisplay", "LayeredFace", "DeskBotFace"}
LCD_ERROR = re.compile("|".join(map(re.escape, DISPLAY_ERRORS)) + r"|DMA|flush|tx_color|draw.bitmap", re.I)
FACE_TIMING = re.compile(r"lcd_tiles=(\d+)/(\d+) skipped_tiles=(\d+) incomplete=(\d+)$")
REPLY_AUDIO = re.compile(
    r"rx=(\d+) rejected=(\d+) decoded=(\d+) errors=(\d+) written=(\d+) "
    r"first_write_ms=(\d+) rx_gap_ms=(\d+) decode_wait_ms=(\d+) decode_ms=(\d+) "
    r"pcm_wait_ms=(\d+) write_gap_ms=(\d+) write_ms=(\d+) "
    r"empty_pcm_with_input=(\d+) empty_pcm_without_input=(\d+)"
    r"(?: first_rx_ms=(\d+) prebuffer_ms=(\d+) start_frames=(\d+)"
    r"(?: missing_frames=(\d+) concealed_frames=(\d+))?)?"
)
PIPELINE_METRIC = r" (?:raster|ready_queue|active_lcd_interval)=\d+/\d+/\d+/\d+/\d+"
FACE_PIPELINE = re.compile(r"mode=(other|idle|listening|speaking|transition) n/mean/p50/p95/max_us"
                           r"((?:" + PIPELINE_METRIC + r")*) quiet=(\d+) frame_ids=(\d+)/(\d+) "
                           r"stack_free_bytes=(\d+)/(\d+)")
FACE_FRAME = re.compile(r"frame=(\d+) mode=(other|idle|listening|speaking|transition) cadence_us=(\d+) "
                        r"raster_us=(\d+) queue_us=(\d+) promote_us=(\d+) damage_us=(\d+) "
                        r"compose_us=(\d+) gfx_us=(\d+) submit_us=(\d+) wait_us=(\d+) "
                        r"tiles=(\d+)/(\d+) stack_free_bytes=(\d+) "
                        r"ready_after_previous_us=(-?\d+) ready_to_promote_us=(\d+) "
                        r"promoted_to_damage_us=(\d+) ready_to_draw_us=(-?\d+) "
                        r"draw_to_finished_us=(\d+) draw_queue_us=(-?\d+)"
                        r"(?: gfx_ready_to_loop_us=(-?\d+) gfx_lock_wait_us=(\d+) gfx_lock_to_timer_us=(\d+)"
                        r" gfx_timer_to_tick_us=(\d+) gfx_tick_to_promote_us=(\d+))?"
                        r"(?: gfx_wait=(?:delay|yield|none)/\d+/\d+ gfx_lcd_to_report_us=-?\d+"
                        r" gfx_report_us=\d+ gfx_report_to_wait_us=-?\d+ gfx_return_to_loop_us=\d+)?"
                        r"(?: promote_pass=(\d+) draw_pass=(\d+) promote_should_render=(yes|no|unknown)"
                        r" promote_to_render_us=(-?\d+) render_to_draw_us=(-?\d+))?"
                        r"(?: worker_start_after_previous_us=(-?\d+) worker_wake_late_us=(-?\d+)"
                        r" worker_prepare_us=(\d+))?")
RESUMED_FRAME = re.compile(r"resumed lcd_px=(\d+)/(\d+) lcd_tiles=(\d+)/(\d+) skipped_tiles=(\d+)$")
SCREEN_PIXELS = 360 * 360
DESTINATIONS = {"menu-open": "MUYU", "menu-back": "DUMMY", "memo-open": "MEMO", "memo-back": "MUYU",
                "alarm-open": "SLEEP", "alarm-back": "MEMO", "timer-open": "POMODORO", "timer-back": "SLEEP",
                "muyu-tap": "MUYU", "timer-test": "TIME_UP",
                "reminder-stop": "DUMMY", "shell-open": "SHELL",
                "shell-back": "POMODORO", "shell-live": "SHELL_LIVE", "shell-archive": "SHELL_ARCHIVE",
                "shell-to-live": "SHELL_LIVE", "shell-to-home": "SHELL"}
TOUCH_PAGES = {action: "home" if page == "DUMMY" else "other" for action, page in DESTINATIONS.items()}
TOUCH_PAGES["home-tap"] = "home"
SHELL_SUBPAGES = {"shell-live", "shell-archive", "shell-to-live", "shell-to-home"}
HOME_ACTIONS = {"home-tap", "menu-open", "timer-test"}
TOUCH_EVENTS = {
    "menu-open": ("ui_bridge", re.compile(r"SWIPE_RIGHT: DUMMY \(\d+\) -> MUYU \(\d+\)")),
    "muyu-tap": ("muyu", re.compile(r"Muyu clicked - switching start/pause")),
    "menu-back": ("ui_bridge", re.compile(r"SWIPE_LEFT: MUYU \(\d+\) -> DUMMY \(\d+\)")),
    "memo-open": ("ui_bridge", re.compile(r"SWIPE_RIGHT: MUYU \(\d+\) -> MEMO \(\d+\)")),
    "memo-back": ("ui_bridge", re.compile(r"SWIPE_LEFT: MEMO \(\d+\) -> MUYU \(\d+\)")),
    "alarm-open": ("ui_bridge", re.compile(r"SWIPE_RIGHT: MEMO \(\d+\) -> SLEEP \(\d+\)")),
    "alarm-back": ("ui_bridge", re.compile(r"SWIPE_LEFT: SLEEP \(\d+\) -> MEMO \(\d+\)")),
    "timer-open": ("ui_bridge", re.compile(r"SWIPE_RIGHT: SLEEP \(\d+\) -> POMODORO \(\d+\)")),
    "timer-back": ("ui_bridge", re.compile(r"SWIPE_LEFT: POMODORO \(\d+\) -> SLEEP \(\d+\)")),
    "timer-test": ("DisplayLab", re.compile(r"reminder shown kind=timer")),
    "reminder-stop": ("DisplayLab", re.compile(r"reminder stopped kind=timer")),
    "shell-open": ("ui_bridge", re.compile(r"SWIPE_RIGHT: POMODORO \(\d+\) -> SHELL \(\d+\)")),
    "shell-back": ("ui_bridge", re.compile(r"SWIPE_LEFT: SHELL \(\d+\) -> POMODORO \(\d+\)")),
}

BASE_STEPS = (
    ("menu-open", "menu-open", "idle"), ("muyu-tap", "muyu-tap", "idle"),
    ("menu-back", "menu-back", "idle"), ("start-listening", "home-tap", "idle"),
    ("return-idle", "home-tap", "listening"),
)
TOOL_STEPS = (
    *BASE_STEPS[:2],
    ("memo-open", "memo-open", "idle"), ("alarm-open", "alarm-open", "idle"),
    ("timer-open", "timer-open", "idle"), ("timer-back", "timer-back", "idle"),
    ("alarm-back", "alarm-back", "idle"), ("memo-back", "memo-back", "idle"),
    *BASE_STEPS[2:4],
    ("listening-menu-open", "menu-open", "listening"), ("listening-menu-back", "menu-back", None),
    BASE_STEPS[4],
    ("timer-test", "timer-test", "idle"), ("reminder-stop", "reminder-stop", None),
    ("reminder-return-idle", "home-tap", "listening"),
)
FIRST_OPEN = {"memo-open": "memo", "alarm-open": "alarm", "timer-open": "timer", "timer-test": "reminder"}
SHELL_ACTIONS = ("shell-open", "shell-live", "shell-archive", "shell-to-live", "shell-to-home", "shell-back")
SHELL_WIDGETS = {"shell-open": "shell-home", "shell-live": "shell-live", "shell-archive": "shell-archive"}
LATENCY_STEPS = (
    *TOOL_STEPS[:5],
    *((f"{action}-{visit}", action, "idle") for visit in ("first", "repeat", "repeat-2")
      for action in SHELL_ACTIONS),
    *TOOL_STEPS[5:],
)


class Observation(IdentityObservation):
    def __init__(self, evidence, *, expected_app=None, expected_device=None, expected_boot=None,
                 touch=None, touch_from=None, retry_on_speech=False, **kwargs):
        super().__init__(**kwargs)
        self.evidence = evidence
        self.expected_app = expected_app
        self.expected_device = expected_device
        self.expected_boot = expected_boot
        self.touch = touch
        self.touch_from = touch_from
        self.retry_on_speech = retry_on_speech
        self.client = None
        self.device = None
        self.memory = None
        self.heap_phases = []
        self.display_samples = []
        self.notes = set()
        self.next_query = 0
        self.touch_request = None
        self.touch_receipt = None
        self.touch_sent_at = None
        self.touch_start = None
        self.touch_completion = None
        self.presentation = None
        self.touch_events = []
        self.cancelled_touches = []
        self.firmware_changed = False
        self.display_errors = 0
        self.incomplete_timing_windows = 0
        self.face_pipeline = []
        self.face_frames = []
        self.reply_audio = []
        self.completed_tiles = 0
        self.home_timing_seen = False
        self.resumed_frame = None
        self.home_refresh_tiles = 0
        self.uncompleted_tiles = 0
        self.skipped_tiles = 0
        self.connection_error = None
        self.stop_at = 0
        self.last_reply = None

    def _line(self, raw):
        timeline = self.timeline
        super()._line(raw)
        if self.device and (self.timeline != timeline or self.identity_reason == "device_changed"):
            self.firmware_changed = True
            self.notes.add("device_or_boot_changed")
        match = LOG.fullmatch(ANSI.sub(b"", raw))
        if not match:
            return
        level, tick, tag, message = (item.decode("utf-8", errors="replace") for item in match.groups())
        if tag == "DeskBotSession" and level == "I" and message.startswith("{"):
            self._reply(message)
            return
        if tag == "DisplayLab" and level == "I":
            present = PRESENT_LOG.fullmatch(message)
            if present:
                self._present(present)
                self._log(tag, message, int(tick))
                return
            heap = HEAP.fullmatch(message)
            # Boot-time samples come from the install log. Only attach live
            # samples after the USB observer has verified this boot's identity.
            if heap and self.device and self.hello and not self.firmware_changed:
                request_id, phase, *values = heap.groups()
                numbers = dict(zip(HEAP_FIELDS, map(int, values)))
                # Firmware reads these counters in sequence while other tasks allocate.
                if max(numbers.values()) <= 0xffffffff:
                    if request_id:
                        self.memory = (request_id, numbers)
                    else:
                        self.heap_phases.append(dict(phase=phase, log_ms=int(tick), **numbers))
                        self._log(tag, message, int(tick))
            action = TOUCH_LOG.fullmatch(message)
            if (action and self.touch_request and (action[1], action[3]) == (self.touch, self.touch_request)
                    and self.touch_completion is None):
                # Session replies use esp_timer. The ESP log prefix may use
                # the RTOS tick clock, which has a different boot offset.
                self.touch_completion = dict(state=action[2], at_ms=int(action[4]), log_ms=int(tick))
            if action:
                self._log(tag, message, int(tick))
            elif message.startswith("reminder "):
                self._touch_evidence(tag, message, int(tick))
        elif tag == "ui_bridge" and message.startswith("SWIPE_"):
            self._touch_evidence(tag, message, int(tick))
        elif tag == "muyu" and message.startswith("Muyu clicked"):
            self._touch_evidence(tag, message, int(tick))
        elif tag == "Application" and message.startswith("STATE: "):
            self._touch_evidence(tag, message, int(tick))
        elif tag == "SystemInfo" and message.startswith("free sram: "):
            self._log(tag, message, int(tick))
        elif tag == "FaceTiming":
            resumed = RESUMED_FRAME.fullmatch(message)
            if (resumed and self.touch in ("menu-back", "reminder-stop") and self._touch_event_seen()
                    and self.resumed_frame is None):
                fields = ("completed_px", "requested_px", "completed_tiles", "requested_tiles", "skipped_tiles")
                self.resumed_frame = dict(zip(fields, map(int, resumed.groups())))
                self._log(tag, message, int(tick))
            counts = FACE_TIMING.search(message)
            if counts:
                complete, requested, skipped, incomplete = map(int, counts.groups())
                self.completed_tiles += complete
                if (self.touch == "menu-back" and not message.startswith("mode=other ")
                        and self._touch_event_seen()):
                    # Each window emits one idle summary. The first after
                    # return may include work from before the menu closed.
                    if self.home_timing_seen and complete == requested and not skipped and not incomplete:
                        self.home_refresh_tiles += complete
                    self.home_timing_seen = True
                # FaceTiming excludes blocks skipped while the menu owns the display.
                self.uncompleted_tiles += max(0, requested - complete)
                self.skipped_tiles += skipped
                self.incomplete_timing_windows += int(complete != requested or skipped > 0 or incomplete > 0)
                self._log(tag, message, int(tick))
        elif tag == "FaceFrame":
            frame = FACE_FRAME.fullmatch(message)
            if frame and self.device and self.hello and not self.firmware_changed:
                names = ("frame_id", "mode", "cadence_us", "raster_us", "queue_us", "promote_us",
                         "damage_us", "compose_us", "gfx_us", "submit_us", "wait_us",
                         "completed_tiles", "requested_tiles", "stack_free_bytes",
                         "ready_after_previous_us", "ready_to_promote_us", "promoted_to_damage_us",
                         "ready_to_draw_us", "draw_to_finished_us", "draw_queue_us",
                         "gfx_ready_to_loop_us", "gfx_lock_wait_us", "gfx_lock_to_timer_us",
                         "gfx_timer_to_tick_us", "gfx_tick_to_promote_us",
                         "promote_pass", "draw_pass", "promote_should_render",
                         "promote_to_render_us", "render_to_draw_us", "worker_start_after_previous_us",
                         "worker_wake_late_us", "worker_prepare_us")
                values = frame.groups()
                self.face_frames.append(dict(log_ms=int(tick), **{
                    name: value if name in ("mode", "promote_should_render") else int(value)
                    for name, value in zip(names, values) if value is not None}))
                self._log(tag, message, int(tick))
        elif tag == "AudioService" and message.startswith("ReplyAudio "):
            audio = REPLY_AUDIO.fullmatch(message.removeprefix("ReplyAudio "))
            if audio and self.device and self.hello and not self.firmware_changed:
                fields = ("received", "rejected", "decoded", "decode_errors", "written",
                          "first_write_ms", "max_receive_gap_ms", "max_decode_wait_ms",
                          "max_decode_ms", "max_pcm_wait_ms", "max_write_gap_ms", "max_write_ms",
                          "empty_pcm_with_input", "empty_pcm_without_input",
                          "first_receive_ms", "prebuffer_ms", "start_frames", "missing_frames",
                          "concealed_frames")
                values = {name: int(value) for name, value in zip(fields, audio.groups()) if value is not None}
                self.reply_audio.append(dict(log_ms=int(tick), **values))
                self._log(tag, message, int(tick))
        elif tag == "FacePipeline":
            pipeline = FACE_PIPELINE.fullmatch(message)
            if pipeline and self.device and self.hello and not self.firmware_changed:
                mode, metrics, quiet, first, last, worker_stack, gfx_stack = pipeline.groups()
                fields = ("count", "mean_us", "p50_us", "p95_us", "max_us")
                values = {name: dict(zip(fields, map(int, sample.split("/"))))
                          for name, sample in (metric.split("=") for metric in metrics.split())}
                self.face_pipeline.append(dict(mode=mode, log_ms=int(tick), metrics=values,
                    quiet_frames=int(quiet), first_frame_id=int(first), last_frame_id=int(last),
                    worker_stack_free_bytes=int(worker_stack), gfx_stack_free_bytes=int(gfx_stack)))
                self._log(tag, message, int(tick))
        elif level in ("W", "E") and tag in LCD_TAGS and LCD_ERROR.search(message):
            self.display_errors += 1
            self._log(tag, message, int(tick))

    def _present(self, match):
        action, request, page, state, *values = match.groups()
        completion = self.touch_completion
        if (self.firmware_changed or self.presentation or not completion
                or (action, request, page) != (self.touch, self.touch_request, DESTINATIONS.get(self.touch))
                or completion["state"] != ("started" if action == "timer-test" else "released")):
            return
        origin, ready, first, frame, pixels, blocks = map(int, values[:6])
        render, convert, submit, swap_total, lcd_total = (int(value or 0) for value in values[6:])
        released_ms = completion["at_ms"]
        departure_ok = (origin // 1000 >= released_ms + 59_000 if action == "timer-test"
                        else origin // 1000 == released_ms)
        if state == "completed" and (not departure_ok or not origin <= ready <= first <= frame
                                     or not (0 < pixels <= SCREEN_PIXELS and blocks > 0)
                                     or (action != "muyu-tap" and pixels != SCREEN_PIXELS)
                                     or (values[6] is not None and page != "DUMMY" and not
                                         (ready <= render <= convert <= submit <= first
                                          and convert > 0 and submit - convert <= swap_total
                                          and first - submit <= lcd_total <= frame - render))):
            self.notes.add("invalid_presentation_timing")
            return
        self.presentation = dict(request_id=request, page=page, state=state,
                                 origin="reminder_due" if action == "timer-test" else "touch_release",
                                 origin_us=origin, page_us=ready, first_us=first, frame_us=frame,
                                 pixels=pixels, blocks=blocks)
        if state == "completed":
            self.presentation.update(ready_delay_us=ready - origin, first_delay_us=first - origin,
                                     frame_delay_us=frame - origin)
            if render:
                self.presentation.update(render_us=render, convert_us=convert, submit_us=submit,
                                         render_queue_us=render - ready, first_draw_us=convert - render,
                                         swap_total_us=swap_total, lcd_total_us=lcd_total)

    def _log(self, tag, message, tick):
        self.evidence.write(f"{self.wall()}\t{tick}\t{tag}\t{message}\n")

    def _touch_evidence(self, tag, message, tick):
        self._log(tag, message, tick)
        if (self.touch_completion and self.touch_completion["state"] in ("released", "started")
                and len(self.touch_events) < 24):
            if self.touch != "timer-test" or message.startswith("reminder "):
                self.touch_events.append(dict(tag=tag, message=message, log_tick_ms=tick,
                                              samples_before=len(self.display_samples)))

    def _reply(self, message):
        if not self.client or not self.hello or self.firmware_changed:
            return
        now = int(self.clock() * 1000)
        try:
            value = json.loads(message, object_pairs_hook=session._unique)
            if (self.last_reply and isinstance(value, dict)
                    and type(value.get("sequence")) is int and type(value.get("at_ms")) is int
                    and (value["sequence"] <= self.last_reply["sequence"]
                         or value["at_ms"] < self.last_reply["at_ms"])):
                raise ValueError("old_display_reply")
            if isinstance(value, dict) and value.get("request_id") == self.touch_request and self.touch_request:
                reply = session.validate_reply(value)
                if (reply["target_id"], reply["boot_id"]) != (self.client.target_id, self.client.boot_id):
                    raise ValueError("touch_identity_changed")
                if reply["state"] == "ready" and (reply["session_id"] != self.client.session_id
                                                  or reply["reason"] != "touch_queued"):
                    raise ValueError("invalid_touch_receipt")
                if self.touch_receipt is None and now - self.touch_sent_at < REQUEST_TIMEOUT_MS:
                    self.last_reply = reply
                    self.touch_receipt = dict(state=reply["state"], reason=reply["reason"], at_ms=reply["at_ms"])
                return
            row = self.client.accept(value, now)
        except (ValueError, UnicodeError, RecursionError):
            self.notes.add("ignored_uncorrelated_reply")
            return
        self.last_reply = row
        if row["schema"] != DISPLAY_SCHEMA:
            if row["state"] == "rejected":
                self.notes.add(row["reason"])
            return
        sample = {key: row[key] for key in ("at_ms", "application", "page", "player", "sleep")}
        sample["received_at"] = self.wall()
        sample["memory"] = self.memory[1] if self.memory and self.memory[0] == row["request_id"] else None
        self.memory = None
        self.display_samples.append(sample)

    def next_frame(self, now):
        hello = self.hello
        if not hello or self.clock() - self.hello_time > HELLO_INTERVAL_MS / 1000 + 2:
            return None
        identity = (hello["device_id"], hello["boot_id"], hello["firmware"]["app_elf_sha256"])
        if self.device and identity != self.device:
            self.firmware_changed = True
            self.notes.add("device_or_boot_changed")
            return None
        self.device = identity
        for expected, actual, reason in (
                (self.expected_device, identity[0], "unexpected_device"),
                (self.expected_boot, identity[1], "unexpected_boot"),
                (self.expected_app, identity[2], "unexpected_app")):
            if expected is not None and expected != actual:
                self.firmware_changed = True
                self.notes.add(reason)
                return None
        if self.client is None:
            self.client = DisplayQueryClient(*identity[:2], "lab-" + uuid4().hex)
        current = self.client.snapshot(now)["state"]
        if now < self.next_query:
            return None
        # Wait for the pending reply before choosing another operation.
        if self.client._pending:
            return None
        if (self.retry_on_speech and self.touch_receipt
                and self.touch_receipt["state"] == "ready" and self.touch_completion
                and self.touch_completion["state"] == "cancelled" and not self.cancelled_touches
                and current and self._touch_ready(current)
                and any(row["at_ms"] >= self.touch_completion["at_ms"]
                        and row["application"]["value"] == "speaking" for row in self.display_samples)):
            # Wait for a fresh listening sample after speech cancelled the first tap.
            self.cancelled_touches.append(dict(receipt=self.touch_receipt, completion=self.touch_completion))
            self.touch_request = self.touch_receipt = self.touch_completion = None
            self.presentation = None
            self.touch_events.clear()
        if (self.touch and self.touch_request is None and current and self.clock() < self.stop_at - 3
                and self._touch_ready(current)):
            self.touch_request = "touch-" + uuid4().hex
            self.touch_start = current["application"]
            self.touch_sent_at = now
            self.next_query = now + session.REPLY_INTERVAL_MS * 2
            return session.encode_request(operation="ui." + self.touch, request_id=self.touch_request,
                                          target_id=self.client.target_id, boot_id=self.client.boot_id,
                                          client_nonce=self.client.nonce, session_id=self.client.session_id)
        if self.touch_request and self.touch_receipt is None and now - self.touch_sent_at < REQUEST_TIMEOUT_MS:
            return None
        self.next_query = now + 1000
        return self.client.request("display" if self.client.session_id else "open", now)

    def _touch_ready(self, current):
        app = current["application"]
        if app["phase"] != "settled" or (self.touch_from is not None and app["value"] != self.touch_from):
            return False
        expected_page = "home" if self.touch in HOME_ACTIONS else "other"
        allowed_app = ("idle", "listening", "speaking")
        if self.touch == "home-tap":
            allowed_app = ("idle", "listening")
        elif self.touch == "timer-test":
            allowed_app = ("idle",)
        return (current["page"]["phase"] == "settled" and current["page"]["value"] == expected_page
                and app["value"] in allowed_app)

    def close_frame(self):
        if not self.client or not self.client.session_id:
            return None
        return session.encode_request(operation="close", request_id="close-" + uuid4().hex,
                                      target_id=self.client.target_id, boot_id=self.client.boot_id,
                                      client_nonce=self.client.nonce, session_id=self.client.session_id)

    def _confirmed_touch(self):
        completion = self.touch_completion
        expected = "started" if self.touch == "timer-test" else "released"
        if (not completion or completion["state"] != expected
                or completion["at_ms"] < self.touch_receipt["at_ms"]):
            return False
        after = [row for row in self.display_samples
                 if row["at_ms"] >= completion["at_ms"] and row["page"]["value"] == TOUCH_PAGES[self.touch]
                 and row["page"]["phase"] == "settled"]
        if self.touch == "home-tap":
            target = "listening" if self.touch_start["value"] == "idle" else "idle"
            return any(row["application"]["revision"] > self.touch_start["revision"]
                       and row["application"]["value"] == target for row in after)
        if self.touch in SHELL_SUBPAGES:
            return bool(self.presentation and self.presentation["state"] == "completed"
                        and after and after[-1]["at_ms"] >= self.presentation["page_us"] // 1000)
        event = self._touch_event()
        return bool(after and event and len(self.display_samples) > event["samples_before"]
                    and after[-1] is self.display_samples[-1])

    def _touch_event(self):
        tag, message = TOUCH_EVENTS[self.touch]
        return next((event for event in self.touch_events
                     if event["tag"] == tag and message.fullmatch(event["message"])
                     and (self.touch != "timer-test" or
                          event["log_tick_ms"] - self.touch_completion["log_ms"] >= 59_000)), None)

    def _touch_event_seen(self):
        return self._touch_event() is not None

    def result(self):
        if self.firmware_changed or self.connection_error:
            return "interrupted"
        if not self.display_samples:
            return "display_unavailable" if self.device else "identity_unavailable"
        if self.display_errors or self.uncompleted_tiles:
            return "display_transport_error"
        if self.touch is None:
            return "observed"
        if self.touch_from is not None and self.touch_request is None:
            return "touch_precondition_unmet"
        if not self.touch_receipt or self.touch_receipt["state"] != "ready":
            return "touch_unavailable"
        return "observed" if self._confirmed_touch() else "touch_outcome_unconfirmed"


@contextmanager
def open_observation_port(port):
    try:
        import serial
    except ModuleNotFoundError as error:
        raise ValueError("Run observe with the ESP-IDF Python that includes pyserial.") from error
    from serial.tools import list_ports

    selected = next((row for row in console.ports(list_ports) if row["port"] == port), None)
    if selected is None:
        raise ValueError(f"{port} is not an enumerated ESP USB Serial/JTAG port.")
    with console.open_console(serial, port) as device:
        device.write_timeout = 0.5
        yield device, lambda: selected in console.ports(list_ports)


def capture_observation(port, seconds, run, *, connection=None, allow_already_idle=False,
                        stop_on_confirmation=False, require_resumed_frame=False, require_presentation=False,
                        **options):
    log = run / "display.log"
    with log.open("w", encoding="utf-8") as evidence, ExitStack() as resources:
        obs = Observation(evidence, **options)
        already_idle = False
        try:
            if connection is None:
                connection = resources.enter_context(open_observation_port(port))
            device, same_port = connection
            obs.stop_at = monotonic() + seconds
            obs.link("connected", port, "display_observation")
            next_check = 0
            while (now := monotonic()) < obs.stop_at:
                if now >= next_check:
                    next_check = now + 1
                    if not same_port():
                        obs.connection_error = "usb_identity_changed"
                        break
                obs.feed(device.read(4096))
                wire = obs.next_frame(int(monotonic() * 1000))
                if obs.firmware_changed or (obs.touch and (obs.display_errors or obs.uncompleted_tiles)):
                    break
                if allow_already_idle and not obs.touch_request and obs.display_samples:
                    current = obs.display_samples[-1]
                    already_idle = (current["page"]["value"] == "home" and current["application"]["value"] == "idle"
                                    and current["application"]["phase"] == "settled")
                    if already_idle:
                        break
                if (stop_on_confirmation and obs.touch_receipt and obs.touch_receipt["state"] == "ready"
                        and obs._confirmed_touch() and (not require_resumed_frame or obs.resumed_frame)
                        and (not require_presentation or obs.presentation)):
                    break
                if require_presentation and obs.presentation and obs.presentation["state"] != "completed":
                    break
                if wire and device.write(wire) != len(wire):
                    raise OSError("USB frame was only partially sent")
            if not obs.connection_error and not obs.firmware_changed and (wire := obs.close_frame()):
                # Closing shares the firmware's reply budget with the last query.
                sleep(session.REPLY_INTERVAL_MS / 1000 + 0.1)
                if device.write(wire) != len(wire):
                    raise OSError("USB session close was only partially sent")
        except OSError as error:
            obs.connection_error = str(error)
        heap = obs.snapshot()["internal_memory"]
    result = obs.result()
    if already_idle and result == "touch_precondition_unmet":
        result = "already_idle"
    if require_presentation and not (obs.firmware_changed or obs.connection_error
                                     or obs.display_errors or obs.uncompleted_tiles):
        if obs.presentation and obs.presentation["state"] != "completed":
            result = "presentation_" + obs.presentation["state"]
        elif not obs.presentation and obs.touch_completion and obs.touch_completion["state"] != "cancelled":
            result = "presentation_unconfirmed"
    report = dict(schema="deskbot.display_menu_observation/v1", result=result,
                  recorded_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  port=port, app_elf_sha256=obs.device[2] if obs.device else None,
                  device_id=obs.device[0] if obs.device else None,
                  boot_id=obs.device[1] if obs.device else None, samples=obs.display_samples,
                  internal_memory=heap, heap_phases=obs.heap_phases, display_errors=obs.display_errors,
                  completed_tiles=obs.completed_tiles, home_refresh_tiles=obs.home_refresh_tiles,
                  resumed_frame=obs.resumed_frame,
                  uncompleted_tiles=obs.uncompleted_tiles,
                  skipped_tiles=obs.skipped_tiles, incomplete_timing_windows=obs.incomplete_timing_windows,
                  face_pipeline=obs.face_pipeline, face_frames=obs.face_frames, reply_audio=obs.reply_audio,
                  touch=dict(action=obs.touch, receipt=obs.touch_receipt, completion=obs.touch_completion,
                             presentation=obs.presentation, initial_application=(obs.touch_start or {}).get("value"),
                             events=obs.touch_events, cancelled_attempts=obs.cancelled_touches) if obs.touch else None,
                  connection_error=obs.connection_error,
                  notes=sorted(obs.notes), log=str(log))
    write_json(run / "report.json", report)
    return report


def run_observation(port, seconds, *, expected_app=None, touch=None):
    if not re.fullmatch(r"COM[1-9][0-9]{0,3}", port) or not 12 <= seconds <= 600:
        raise ValueError("Use an explicit COM port and a duration of 12–600 seconds.")
    if expected_app is not None and not re.fullmatch(r"[0-9a-f]{64}", expected_app):
        raise ValueError("--app requires the complete App ELF SHA-256.")
    run = new_run("device-observations", "display-menu")
    print(f"{port} · {run / 'display.log'}", flush=True)
    report = capture_observation(port, seconds, run, expected_app=expected_app, touch=touch)
    print(f"{report['result']} · {len(report['samples'])} samples · {report['display_errors']} display errors"
          f" · {report['uncompleted_tiles']} uncompleted tiles · {run / 'report.json'}")
    return report


def first_open_memory(row, widget):
    completion = (row.get("touch") or {}).get("completion")
    if not completion:
        return {}
    prefix = f"{widget}-widgets-"
    return {sample["phase"].removeprefix(prefix): sample for sample in row["heap_phases"]
            if sample["phase"] in (prefix + "before", prefix + "after")
            and sample["log_ms"] >= completion["log_ms"]}


def presentation_summary(steps):
    groups = {}
    for step in steps:
        if step.get("presentation_expected"):
            visit = step.get("visit")
            key = (step["action"], step["initial_application"], visit)
            groups.setdefault(key, []).append(step)
    result = []
    for (action, application, visit), rows in groups.items():
        completed = [row["presentation"] for row in rows if row["result"] == "observed"
                     and row["presentation"] and row["presentation"]["state"] == "completed"]
        stats = {}
        for field in ("ready_delay_us", "first_delay_us", "frame_delay_us", *LVGL_PHASES):
            values = sorted(row[field] for row in completed if field in row)
            if values:
                stats[field] = dict(p50=values[ceil(len(values) * .50) - 1],
                                    p95=values[ceil(len(values) * .95) - 1], max=values[-1])
        memory = {field: min(row["memory_floor"][field] for row in rows if field in row["memory_floor"])
                  for field in HEAP_FIELDS if any(field in row["memory_floor"] for row in rows)}
        result.append(dict(action=action, application=application, visit=visit, attempted=len(rows),
                           completed=len(completed), memory_floor=memory, **stats))
    return result


FOCUS_ROUTES = {
    "listening-menu-back": ("start-listening", "return-idle"),
    "reminder-stop": ("timer-test", "reminder-return-idle"),
}


def focus_steps(step, state):
    """Replay a complete home-to-home segment. Widgets may already exist."""
    if step not in FOCUS_ROUTES or state not in ("idle", "listening", "speaking"):
        raise ValueError("unknown focus step or application state")
    start, end = FOCUS_ROUTES[step]
    order = [name for name, _, _ in TOOL_STEPS]
    route = TOOL_STEPS[order.index(start):order.index(end) + 1]
    return [(name, action, state if name == step else initial) for name, action, initial in route]


def run_install_regression(folder, *, plan_id, hello, require_install_boot, frame_timing, suite="basic",
                           focus=None, expected_boot=None):
    """Run one diagnostic sequence under an exclusive port and a single boot."""
    if focus and (suite != "tools" or not expected_boot or require_install_boot):
        raise ValueError("focus needs the verified tools boot")
    steps = focus_steps(*focus) if focus else {"basic": BASE_STEPS, "tools": TOOL_STEPS, "latency": LATENCY_STEPS}[suite]
    directory = folder / "display-regression"
    directory.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="run-", dir=directory))
    report_path = run / "report.json"
    port = "COM4"
    boot_id = hello["boot_id"] if require_install_boot else expected_boot
    expected_app = hello["firmware"]["app_elf_sha256"]
    timed = suite == "latency"
    tools = suite in ("tools", "latency")
    report = dict(schema="deskbot.display_menu_install_check/v1", plan_id=plan_id, suite=suite,
                  port=port, device_id=hello["device_id"], app_elf_sha256=expected_app,
                  install_boot_id=hello["boot_id"], boot_id=None, steps=[], result="in_progress",
                  started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    if focus:
        report.update(suite="focus", focus=focus[0], target_state=focus[1])
    write_json(report_path, report)
    try:
        with open_observation_port(port) as connection:
            for step, touch, start in steps:
                step_run = run / step
                step_run.mkdir()
                check_home_refresh = step == "menu-back" and frame_timing
                return_idle = step in ("return-idle", "reminder-return-idle")
                check_resumed_frame = tools and (check_home_refresh or touch == "reminder-stop")
                aligned = focus is not None and step == focus[0]
                require_presentation = aligned or (timed and touch in DESTINATIONS)
                retry_on_speech = tools and return_idle
                duration = 26 if check_home_refresh else 20
                if touch == "timer-test":
                    duration = 95
                elif retry_on_speech or aligned:
                    duration = 45
                if aligned:
                    hint = " · 请说一句话，等小智回答" if step == "listening-menu-back" and start == "speaking" else ""
                    print(f"{step} · waiting for {start}{hint}", file=sys.stderr, flush=True)
                row = capture_observation(port, duration, step_run, connection=connection,
                                          expected_app=expected_app, expected_device=hello["device_id"],
                                          expected_boot=boot_id, touch=touch, touch_from=start,
                                          allow_already_idle=return_idle,
                                          retry_on_speech=retry_on_speech,
                                          stop_on_confirmation=tools,
                                          require_resumed_frame=check_resumed_frame,
                                          require_presentation=require_presentation)
                if (row["device_id"] == hello["device_id"] and row["app_elf_sha256"] == expected_app
                        and row["boot_id"] is not None and (boot_id is None or boot_id == row["boot_id"])):
                    boot_id = boot_id or row["boot_id"]
                    report["boot_id"] = boot_id
                result = row["result"]
                resumed = row.get("resumed_frame")
                if result == "observed" and check_resumed_frame:
                    if (not resumed or resumed["completed_px"] < SCREEN_PIXELS
                            or resumed["completed_px"] != resumed["requested_px"] or resumed["skipped_tiles"]
                            or resumed["completed_tiles"] != resumed["requested_tiles"]):
                        result = "home_first_frame_unconfirmed"
                elif result == "observed" and check_home_refresh and not row["home_refresh_tiles"]:
                    result = "home_refresh_unconfirmed"
                memory_evidence = {}
                if not focus and step in FIRST_OPEN:
                    memory = first_open_memory(row, FIRST_OPEN[step])
                    missing_phases = [phase for phase in ("before", "after") if phase not in memory]
                    memory_evidence = dict(first_open_memory=memory, missing_memory_phases=missing_phases)
                if result == "observed" and memory_evidence:
                    if missing_phases or memory["after"]["log_ms"] < memory["before"]["log_ms"]:
                        result = "first_open_memory_unconfirmed"
                    elif not memory["after"]["dma_largest"]:
                        result = "internal_dma_unavailable"
                if return_idle and result in ("observed", "already_idle"):
                    current = row["samples"][-1]
                    if (current["page"]["value"] != "home" or current["application"]["value"] != "idle"
                            or current["application"]["phase"] != "settled"):
                        result = "idle_unconfirmed"
                timing_evidence = {}
                if timed:
                    request = row.get("touch") or {}
                    memory = [sample["memory"] for sample in row["samples"] if sample.get("memory")]
                    visit = None
                    if touch in SHELL_WIDGETS:
                        creation = first_open_memory(row, SHELL_WIDGETS[touch])
                        visit = "created" if {"before", "after"} <= creation.keys() else (
                            "creation_unconfirmed" if creation else "reused")
                        memory_evidence.update(widget_creation_memory=creation)
                    elif touch in SHELL_ACTIONS:
                        visit = "repeat" if "-repeat" in step else "first"
                    timing_evidence = dict(action=touch, initial_application=request.get("initial_application"),
                                           visit=visit,
                                           presentation_expected=require_presentation,
                                           presentation=request.get("presentation"),
                                           memory_floor={field: min(sample[field] for sample in memory)
                                                         for field in HEAP_FIELDS} if memory else {})
                report["steps"].append(dict(step=step, result=result, boot_id=row["boot_id"],
                                            samples=len(row["samples"]), display_errors=row["display_errors"],
                                            uncompleted_tiles=row["uncompleted_tiles"],
                                            report=f"{step}/report.json",
                                            **memory_evidence,
                                            **timing_evidence,
                                            **({"resumed_frame": resumed} if check_resumed_frame else {})))
                if timed:
                    report["presentation_summary"] = presentation_summary(report["steps"])
                write_json(report_path, report)
                if result not in ("observed", "already_idle"):
                    report.update(result="failed", failed_step=step, reason=result)
                    break
            else:
                report["result"] = "passed"
    except (OSError, ValueError) as error:
        report.update(result="failed", reason="observation_unavailable", error=str(error))
    report["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_json(report_path, report)
    summary = {key: report[key] for key in ("result", "boot_id", "failed_step", "reason") if key in report}
    return summary | {"report": str(report_path)}
