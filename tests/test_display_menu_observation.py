"""Check the display capture and the diagnostic touch adapter on the host."""

import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from firmware.body.scripts import display_menu_layout as layout
from protocol import studio_usb_session as session
from scripts import display_menu_observation as display


DEVICE = "device-" + "a" * 32
BOOT = "boot-" + "b" * 32
SESSION = "session-" + "b" * 32 + "-1"
APP = "c" * 64


class DisplayMenuObservationTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.log = io.StringIO()
        self.obs = display.Observation(self.log, clock=lambda: self.now / 1000, wall=lambda: "now")
        self.obs.stop_at = 20
        self.obs.link("connected", "COM4")
        hello = dict(schema="deskbot.device_link/v1", message_type="hello", device_id=DEVICE, boot_id=BOOT,
                     sequence=1, uptime_ms=5000, firmware=dict(edition="E3b", version="v1", app_elf_sha256=APP),
                     hardware=dict(chip="esp32s3", board="esp_vocat", flash_bytes=33554432, psram_bytes=16777216),
                     capabilities=["device_identity"], transport="usb_console", controls_available=False,
                     catalog_id=None, limits=dict(max_frame_bytes=2048, hello_interval_ms=10000))
        self.feed(5190, "DeskBotLink", json.dumps(hello))

    def feed(self, tick, tag, message, level="I"):
        self.obs.feed(f"\x1b[32m{level} ({tick}) {tag}: {message}\x1b[0m\r\n".encode())

    def request(self, now):
        self.now = now
        raw = self.obs.next_frame(now)
        self.assertIsNotNone(raw, self.obs.notes)
        return session.decode_request(raw)

    def reply(self, request, seq, app=None, page="home", **changes):
        common = dict(request_id=request["request_id"], target_id=DEVICE, boot_id=BOOT,
                      sequence=seq, session_id=SESSION, at_ms=5000+self.now, lease_ms=30000,
                      controls_available=False)
        if app is None:
            row = dict(schema=session.SCHEMA, message_type="session", state="ready", reason="session_opened")
        else:
            row = dict(schema=display.DISPLAY_SCHEMA, message_type="display", sleep="unknown",
                       application=dict(revision=seq, phase="settled", value=app),
                       page=dict(revision=seq, phase="settled", value=page),
                       player=dict(revision=1, state="initialized"),
                       preview=dict(available=False, reason="application_busy" if app != "idle"
                                    else "not_home" if page != "home" else "sleep_unknown"))
        value = common | row | changes
        self.feed(value["at_ms"] + 190, "DeskBotSession", json.dumps(value))

    def initialize(self, *, app="idle"):
        self.reply(self.request(0), 1)
        self.reply(self.request(1000), 2, app)

    def test_passive_status_and_correlated_memory(self):
        self.initialize()
        query = self.request(2000)
        self.feed(7190, "DisplayLab", f"memory req={query['request_id']} "
                  "internal_free=21500 internal_min=9000 dma_largest=10240 psram_free=11000000")
        self.reply(query, 3, "idle")
        self.assertIsNone(self.obs.display_samples[0]["memory"])
        self.assertEqual(self.obs.display_samples[1]["memory"]["dma_largest"], 10240)
        self.assertEqual(self.obs.result(), "observed")

    def test_stage_memory_keeps_the_requested_sample(self):
        self.initialize()
        query = self.request(2000)
        metrics = "internal_free=21500 internal_min=9000 dma_largest=10240 psram_free=11000000"
        self.feed(7190, "DisplayLab", f"memory req={query['request_id']} {metrics}")
        self.feed(7191, "DisplayLab", f"memory phase=memo-visible {metrics}")
        self.reply(query, 3, "idle")
        self.assertEqual(self.obs.display_samples[-1]["memory"]["dma_largest"], 10240)
        self.assertEqual(self.obs.heap_phases, [
            dict(phase="memo-visible", log_ms=7191, internal_free=21500, internal_min=9000,
                 dma_largest=10240, psram_free=11000000)
        ])

    def test_memory_counters_can_change_between_reads(self):
        self.initialize()
        self.feed(6300, "DisplayLab", "memory phase=wake-word-after "
                  "internal_free=512 internal_min=180 dma_largest=1024 psram_free=11000000")
        self.assertEqual(self.obs.heap_phases[0]["dma_largest"], 1024)

    def test_reply_audio_telemetry_is_correlated_to_the_verified_device(self):
        self.initialize()
        message = ("ReplyAudio rx=41 rejected=0 decoded=41 errors=0 written=41 first_write_ms=128 "
                   "rx_gap_ms=67 decode_wait_ms=5 decode_ms=7 pcm_wait_ms=13 write_gap_ms=64 "
                   "write_ms=17 empty_pcm_with_input=0 empty_pcm_without_input=0")
        self.feed(7350, "AudioService", message)

        [sample] = self.obs.reply_audio
        self.assertEqual(sample, dict(log_ms=7350, received=41, rejected=0, decoded=41, decode_errors=0,
                                      written=41, first_write_ms=128, max_receive_gap_ms=67,
                                      max_decode_wait_ms=5, max_decode_ms=7, max_pcm_wait_ms=13,
                                      max_write_gap_ms=64, max_write_ms=17,
                                      empty_pcm_with_input=0, empty_pcm_without_input=0))
        self.assertIn("\tAudioService\t" + message, self.log.getvalue())

        self.feed(8100, "AudioService", message + " first_rx_ms=45 prebuffer_ms=73 start_frames=3")
        self.assertEqual(self.obs.reply_audio[1],
                         dict(sample, log_ms=8100, first_receive_ms=45, prebuffer_ms=73, start_frames=3))

        concealed = message + (" first_rx_ms=45 prebuffer_ms=23 start_frames=3"
                               " missing_frames=3 concealed_frames=2")
        self.feed(9100, "AudioService", concealed)
        self.assertEqual(self.obs.reply_audio[2], dict(
            sample, log_ms=9100, first_receive_ms=45, prebuffer_ms=23, start_frames=3,
            missing_frames=3, concealed_frames=2))

    def test_malformed_reply_audio_telemetry_is_ignored(self):
        self.initialize()
        self.feed(7350, "AudioService", "ReplyAudio rx=41 decode_ms=7")
        self.assertEqual(self.obs.reply_audio, [])

    def test_stage_memory_requires_confirmed_boot(self):
        metrics = "internal_free=21500 internal_min=9000 dma_largest=10240 psram_free=11000000"
        self.feed(7190, "DisplayLab", f"memory phase=wake-word-after {metrics}")
        new_boot = "boot-" + "d" * 32
        hello = {**self.obs.hello, "boot_id": new_boot}
        self.feed(5190, "DeskBotLink", json.dumps(hello))
        self.assertEqual(self.request(0)["boot_id"], new_boot)
        self.feed(5200, "DisplayLab", f"memory phase=memo-visible {metrics}")
        self.assertEqual([row["phase"] for row in self.obs.heap_phases], ["memo-visible"])

    def test_boot_banner_stops_accepting_phase_samples(self):
        metrics = "internal_free=21500 internal_min=9000 dma_largest=10240 psram_free=11000000"
        self.initialize()
        new_boot = "boot-" + "e" * 32
        hello = {**self.obs.hello, "boot_id": new_boot}
        self.feed(7190, "DisplayLab", f"memory phase=confirmed-boot {metrics}")
        self.obs.feed(b"ESP-ROM:esp32s3-20210327\r\n")
        self.feed(700, "DisplayLab", f"memory phase=before-new-hello {metrics}")
        self.feed(5190, "DeskBotLink", json.dumps(hello))
        self.feed(5200, "DisplayLab", f"memory phase=new-boot {metrics}")
        self.assertEqual([row["phase"] for row in self.obs.heap_phases], ["confirmed-boot"])
        self.assertEqual(self.obs.result(), "interrupted")

    def test_timing_skips_and_transport_error(self):
        self.initialize()
        self.feed(6300, "FaceTiming", "mode=idle lcd_tiles=42/42 skipped_tiles=2 incomplete=1")
        self.assertEqual((self.obs.completed_tiles, self.obs.incomplete_timing_windows), (42, 1))
        self.assertEqual((self.obs.uncompleted_tiles, self.obs.skipped_tiles), (0, 2))
        self.assertEqual(self.obs.result(), "observed")
        self.feed(6310, "esp_lvgl:bridge_v9", "flush failed", level="E")
        self.assertEqual(self.obs.result(), "display_transport_error")

    def test_pipeline_keeps_worker_copy_cadence_and_stack_units(self):
        self.initialize()
        self.feed(6300, "FacePipeline", "mode=idle n/mean/p50/p95/max_us "
                  "raster=3/12000/12000/14000/14000 ready_queue=3/2000/2000/3000/3000 "
                  "active_lcd_interval=2/40000/40000/40000/40000 "
                  "quiet=1 frame_ids=21/23 stack_free_bytes=1900/2600")
        self.assertEqual(self.obs.face_pipeline, [dict(mode="idle", log_ms=6300, metrics={
            "raster": dict(count=3, mean_us=12000, p50_us=12000, p95_us=14000, max_us=14000),
            "ready_queue": dict(count=3, mean_us=2000, p50_us=2000, p95_us=3000, max_us=3000),
            "active_lcd_interval": dict(count=2, mean_us=40000, p50_us=40000, p95_us=40000, max_us=40000)
        }, quiet_frames=1, first_frame_id=21, last_frame_id=23,
            worker_stack_free_bytes=1900, gfx_stack_free_bytes=2600)])
        self.assertIn("FacePipeline", self.log.getvalue())
        self.assertEqual(self.obs.completed_tiles, 0)

    def test_pipeline_requires_current_identity_and_accepts_quiet_only_windows(self):
        quiet = "mode=idle n/mean/p50/p95/max_us quiet=4 frame_ids=0/0 stack_free_bytes=0/2300"
        self.feed(6300, "FacePipeline", quiet)
        self.assertEqual(self.obs.face_pipeline, [])
        self.initialize()
        self.feed(6301, "FacePipeline", quiet)
        self.assertEqual(self.obs.face_pipeline[-1]["metrics"], {})
        self.obs.feed(b"ESP-ROM:esp32s3-20210327\r\n")
        self.feed(6302, "FacePipeline", quiet)
        self.assertEqual(len(self.obs.face_pipeline), 1)

    def test_long_frame_keeps_stage_costs_and_lcd_completion_under_one_frame_id(self):
        self.initialize()
        log = ("frame=11 mode=idle cadence_us=100000 raster_us=14000 queue_us=900 "
                  "promote_us=30 damage_us=50 compose_us=2000 gfx_us=42000 submit_us=5000 wait_us=8000 "
                  "tiles=2/2 stack_free_bytes=1900 ready_after_previous_us=24000 ready_to_promote_us=900 "
                  "promoted_to_damage_us=50 ready_to_draw_us=20900 draw_to_finished_us=40000 "
                  "draw_queue_us=19050")
        self.feed(6300, "FaceFrame", log)
        self.assertEqual(self.obs.face_frames, [dict(log_ms=6300, frame_id=11, mode="idle",
            cadence_us=100000, raster_us=14000, queue_us=900, promote_us=30, damage_us=50,
            compose_us=2000, gfx_us=42000, submit_us=5000, wait_us=8000,
            completed_tiles=2, requested_tiles=2, stack_free_bytes=1900, ready_after_previous_us=24000,
            ready_to_promote_us=900, promoted_to_damage_us=50, ready_to_draw_us=20900,
            draw_to_finished_us=40000, draw_queue_us=19050)])
        gfx = (" gfx_ready_to_loop_us=100 gfx_lock_wait_us=20 gfx_lock_to_timer_us=80"
               " gfx_timer_to_tick_us=600 gfx_tick_to_promote_us=100"
               " gfx_wait=delay/3/39030 gfx_lcd_to_report_us=100 gfx_report_us=50"
               " gfx_report_to_wait_us=10 gfx_return_to_loop_us=10")
        self.feed(6301, "FaceFrame", log + gfx)
        gated = (log + gfx + " promote_pass=22 draw_pass=23 promote_should_render=no"
                 " promote_to_render_us=18300 render_to_draw_us=800")
        self.feed(6302, "FaceFrame", gated)
        self.feed(6303, "FaceFrame", gated +
                  " worker_start_after_previous_us=-300 worker_wake_late_us=4300 worker_prepare_us=200")
        self.assertEqual(len(self.obs.face_frames), 4)
        self.assertEqual(self.obs.face_frames[1]["gfx_ready_to_loop_us"], 100)
        self.assertEqual(self.obs.face_frames[2], dict(self.obs.face_frames[1], log_ms=6302,
            promote_pass=22, draw_pass=23, promote_should_render="no",
            promote_to_render_us=18300, render_to_draw_us=800))
        self.assertEqual(self.obs.face_frames[3], dict(self.obs.face_frames[2], log_ms=6303,
            worker_start_after_previous_us=-300, worker_wake_late_us=4300, worker_prepare_us=200))

    def test_uncompleted_tiles_fail_without_driver_error_log(self):
        self.initialize()
        self.feed(6300, "FaceTiming", "mode=transition lcd_tiles=42/44 skipped_tiles=0 incomplete=1")
        self.assertEqual(self.obs.uncompleted_tiles, 2)
        self.assertEqual(self.obs.display_errors, 0)
        self.assertEqual(self.obs.result(), "display_transport_error")

    def test_shell_timing_uses_the_matching_release_and_completed_refresh(self):
        self.obs.touch = "shell-live"
        self.initialize()
        query = self.request(2000)
        self.reply(query, 3, "idle", "other")
        touch = self.request(3000)
        self.reply(touch, 4, reason="touch_queued")
        request = touch["request_id"]
        self.feed(8250, "DisplayLab", f"touch shell-live released req={request} at_ms=8060")
        trace = (f"present action=shell-live req={request} page=SHELL_LIVE state=completed "
                 "origin_us=8060234 page_us=8070123 first_us=8080444 frame_us=8090555 pixels=129600 blocks=9")
        self.feed(8283, "DisplayLab", trace.replace(request, "touch-" + "f" * 32))
        self.assertIsNone(self.obs.presentation)
        self.feed(8283, "DisplayLab", trace.replace("first_us=8080444", "first_us=8000000"))
        self.assertIn("invalid_presentation_timing", self.obs.notes)
        self.assertIsNone(self.obs.presentation)
        phases = (" render_us=8073123 convert_us=8079434 submit_us=8079555"
                  " swap_total_us=500 lcd_total_us=8500")
        self.feed(8283, "DisplayLab", trace.replace("pixels=129600", "pixels=43200") + phases)
        self.assertIsNone(self.obs.presentation)
        self.feed(8283, "DisplayLab", trace + phases)
        self.reply(self.request(4000), 5, "idle", "other")
        self.assertEqual(self.obs.result(), "observed")
        self.assertEqual(self.obs.presentation["frame_delay_us"], 30321)
        self.assertEqual(self.obs.presentation["render_queue_us"], 3000)
        self.assertEqual(self.obs.presentation["first_draw_us"], 6311)

    def test_presentation_summary_keeps_incomplete_attempts_out_of_percentiles(self):
        rows = [
            dict(step="shell-open-repeat", action="shell-open", initial_application="idle",
                 visit="reused",
                 presentation_expected=True, result="observed",
                 presentation=dict(state="completed", ready_delay_us=100, first_delay_us=200, frame_delay_us=500),
                 memory_floor=dict(dma_largest=8192)),
            dict(step="shell-open-repeat-2", action="shell-open", initial_application="idle",
                 visit="reused",
                 presentation_expected=True, result="presentation_timed_out", presentation=None,
                 memory_floor=dict(dma_largest=4096)),
        ]
        [group] = display.presentation_summary(rows)
        self.assertEqual((group["attempted"], group["completed"], group["visit"]), (2, 1, "reused"))
        self.assertEqual(group["frame_delay_us"], dict(p50=500, p95=500, max=500))
        self.assertEqual(group["memory_floor"], dict(dma_largest=4096))

    def test_one_touch_and_known_release_clock(self):
        self.obs.touch = "menu-open"
        self.initialize()
        touch = self.request(2000)
        self.assertEqual(touch["operation"], "ui.menu-open")
        self.reply(touch, 3, reason="touch_queued")
        self.feed(7215, "DisplayLab", f"touch menu-open released req={touch['request_id']} at_ms=7025")
        self.feed(7216, "ui_bridge", "SWIPE_RIGHT: DUMMY (0) -> MUYU (1)")
        status = self.request(2500)
        self.assertEqual(status["operation"], "display")
        self.reply(status, 4, "idle", "other")
        self.assertEqual(self.obs.result(), "observed")
        self.assertEqual(session.decode_request(self.obs.close_frame())["operation"], "close")

    def test_touch_does_not_confirm_on_queue_receipt_alone(self):
        self.obs.touch = "menu-open"
        self.initialize()
        touch = self.request(2000)
        self.reply(touch, 3, reason="touch_queued")
        self.reply(self.request(2500), 4, "idle", "other")
        self.assertEqual(self.obs.result(), "touch_outcome_unconfirmed")

    def test_home_tap_waits_out_speaking(self):
        self.obs.touch = "home-tap"
        self.initialize(app="speaking")
        query = self.request(2000)
        self.assertEqual(query["operation"], "display")
        self.reply(query, 3, "idle")
        self.assertEqual(self.request(3000)["operation"], "ui.home-tap")

    def test_reboot_interrupts_run(self):
        self.initialize()
        self.obs.feed(b"ESP-ROM:esp32s3-20210327\r\n")
        self.assertEqual(self.obs.result(), "interrupted")

    def test_live_identity_must_match_before_opening_a_touch_session(self):
        hello = json.dumps(self.obs.hello).encode()
        for field, wrong in (("device", "device-" + "d" * 32), ("boot", "boot-" + "e" * 32), ("app", "f" * 64)):
            with self.subTest(field=field):
                obs = display.Observation(self.log, touch="menu-open", **{"expected_" + field: wrong})
                obs.link("connected", "COM4")
                self.assertIsNone(obs.next_frame(0))
                obs.feed(b"I (5190) DeskBotLink: " + hello + b"\n")
                self.assertIsNone(obs.next_frame(0))
                self.assertIsNone(obs.client)
                self.assertIn("unexpected_" + field, obs.notes)
                self.assertEqual(obs.result(), "interrupted")

    def test_menu_return_excludes_counts_from_the_first_timing_window(self):
        self.obs.touch = "menu-back"
        self.reply(self.request(0), 1)
        self.reply(self.request(1000), 2, "idle", "other")
        touch = self.request(2000)
        self.reply(touch, 3, reason="touch_queued")
        self.feed(7215, "DisplayLab", f"touch menu-back released req={touch['request_id']} at_ms=7025")
        self.feed(7216, "ui_bridge", "SWIPE_LEFT: MUYU (1) -> DUMMY (0)")
        self.reply(self.request(2500), 4, "idle")
        self.feed(7790, "FaceTiming", "resumed lcd_px=129600/129600 lcd_tiles=6/6 skipped_tiles=0")
        self.feed(7791, "FaceTiming", "resumed lcd_px=500/500 lcd_tiles=1/1 skipped_tiles=0")
        self.assertEqual(self.obs.resumed_frame["completed_px"], 129600)
        self.feed(7800, "FaceTiming", "mode=idle lcd_tiles=42/42 skipped_tiles=0 incomplete=0")
        self.feed(7801, "FaceTiming", "mode=idle lcd_tiles=10/10 skipped_tiles=2 incomplete=1")
        self.assertEqual(self.obs.home_refresh_tiles, 0)
        self.feed(12800, "FaceTiming", "mode=idle lcd_tiles=0/0 skipped_tiles=5 incomplete=5")
        self.assertEqual(self.obs.home_refresh_tiles, 0)
        self.feed(17800, "FaceTiming", "mode=idle lcd_tiles=51/51 skipped_tiles=0 incomplete=0")
        self.assertEqual(self.obs.home_refresh_tiles, 51)
        self.assertEqual(self.obs.result(), "observed")

    def test_install_regression_preserves_first_failure_and_pins_the_boot(self):
        hello = self.obs.hello
        for require_install_boot in (True, False):
            with self.subTest(require_install_boot=require_install_boot), tempfile.TemporaryDirectory() as temp:
                live_boot = BOOT if require_install_boot else "boot-" + "e" * 32
                connection = object()

                def capture(port, seconds, run, **options):
                    self.assertEqual(port, "COM4")
                    self.assertIs(options["connection"], connection)
                    self.assertEqual(options["expected_app"], APP)
                    self.assertEqual(options["expected_device"], DEVICE)
                    first_step = run.name == "menu-open"
                    self.assertEqual(options["expected_boot"], None if first_step and not require_install_boot else live_boot)
                    row = dict(result="observed", device_id=DEVICE, app_elf_sha256=APP, boot_id=live_boot,
                               samples=[], display_errors=0, uncompleted_tiles=0, home_refresh_tiles=0)
                    display.write_json(run / "report.json", row)
                    return row

                with (patch.object(display, "open_observation_port") as serial,
                      patch.object(display, "capture_observation", side_effect=capture)):
                    serial.return_value.__enter__.return_value = connection
                    result = display.run_install_regression(Path(temp), plan_id="plan", hello=hello,
                                                            require_install_boot=require_install_boot, frame_timing=True)
                serial.assert_called_once_with("COM4")
                report_path = Path(result["report"])
                report = json.loads(report_path.read_bytes())
                self.assertEqual(report["boot_id"], live_boot)
                self.assertEqual([row["step"] for row in report["steps"]], ["menu-open", "muyu-tap", "menu-back"])
                self.assertEqual((result["result"], result["reason"]), ("failed", "home_refresh_unconfirmed"))
                self.assertTrue((report_path.parent / "menu-back/report.json").is_file())

    def test_test_timer_requires_a_real_due_event_and_settled_reminder(self):
        self.obs.touch = "timer-test"
        self.obs.stop_at = 95
        self.initialize()
        touch = self.request(2000)
        self.reply(touch, 3, reason="touch_queued")
        self.feed(7215, "DisplayLab", f"action timer-test started req={touch['request_id']} at_ms=7025")
        self.feed(7216, "DisplayLab", "reminder shown kind=timer")
        query = self.request(2500)
        self.reply(query, 4, "idle", "other")
        self.assertEqual(self.obs.result(), "touch_outcome_unconfirmed")
        for sequence, now in enumerate(range(3500, 62500, 1000), start=5):
            self.now = now
            if (now - 3500) % 10000 == 0:
                self.feed(now + 5190, "DeskBotLink", json.dumps({
                    **self.obs.hello, "sequence": self.obs.hello["sequence"] + 1, "uptime_ms": now + 5000}))
            self.reply(self.request(now), sequence, "idle", "home")
        self.feed(67215, "DisplayLab", "reminder shown kind=alarm")
        self.assertEqual(self.obs.result(), "touch_outcome_unconfirmed")
        self.feed(67216, "DisplayLab", "reminder shown kind=timer")
        self.assertEqual(self.obs.result(), "touch_outcome_unconfirmed")
        self.reply(self.request(62500), sequence + 1, "idle", "other")
        self.assertEqual(self.obs.result(), "observed")

    def test_return_to_idle_retries_one_cancelled_tap_after_speech(self):
        self.obs.touch = "home-tap"
        self.obs.touch_from = "listening"
        self.obs.retry_on_speech = True
        self.initialize(app="listening")
        tap = self.request(2000)
        self.reply(tap, 3, reason="touch_queued")
        self.feed(7215, "DisplayLab", f"touch home-tap cancelled req={tap['request_id']} at_ms=7025")
        query = self.request(2500)
        self.assertEqual(query["operation"], "display")
        self.reply(query, 4, "speaking")
        query = self.request(3500)
        self.assertEqual(query["operation"], "display")
        self.reply(query, 5, "listening")
        retry = self.request(4500)
        self.assertEqual(retry["operation"], "ui.home-tap")
        self.assertNotEqual(retry["request_id"], tap["request_id"])
        self.assertEqual(len(self.obs.cancelled_touches), 1)
        self.reply(retry, 6, reason="touch_queued")
        self.feed(9715, "DisplayLab", f"touch home-tap released req={retry['request_id']} at_ms=9525")
        self.reply(self.request(5000), 7, "idle")
        self.assertEqual(self.obs.result(), "observed")

    def test_focus_waits_for_the_selected_state_and_honors_timeout(self):
        for step, route in (("listening-menu-back", ["start-listening", "listening-menu-open", "listening-menu-back"]),
                            ("reminder-stop", ["timer-test", "reminder-stop"])):
            seen = []
            def capture(port, seconds, run, **opts):
                seen.append(run.name)
                self.assertEqual(opts["expected_boot"], BOOT)
                if run.name == step:
                    self.assertEqual(opts["touch_from"], "speaking")
                    self.assertTrue(opts["require_presentation"])
                return dict(result="touch_precondition_unmet" if run.name == step else "observed",
                            device_id=DEVICE, app_elf_sha256=APP, boot_id=BOOT,
                            samples=[{}], display_errors=0, uncompleted_tiles=0)
            with (tempfile.TemporaryDirectory() as temp, patch.object(display, "open_observation_port"),
                  patch.object(display, "capture_observation", side_effect=capture)):
                result = display.run_install_regression(Path(temp), plan_id="plan", hello=self.obs.hello,
                    require_install_boot=False, frame_timing=True, suite="tools", expected_boot=BOOT,
                    focus=(step, "speaking"))
                self.assertEqual(seen, route)
                self.assertEqual(result["reason"], "touch_precondition_unmet")
                self.assertEqual(json.loads(Path(result["report"]).read_bytes())["suite"], "focus")

    def test_tools_regression_collects_first_open_memory_on_same_boot(self):
        hello = self.obs.hello
        for failure in (None, "first_open_memory_unconfirmed", "internal_dma_unavailable",
                        "home_first_frame_unconfirmed"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as temp:
                def capture(port, seconds, run, **options):
                    self.assertEqual(options["expected_boot"], BOOT)
                    if run.name == "timer-test":
                        self.assertGreater(seconds, 60)
                    widget = display.FIRST_OPEN.get(run.name)
                    phases = []
                    if widget:
                        phases.extend([dict(phase=widget + "-widgets-before", log_ms=90, dma_largest=0),
                                       dict(phase=widget + "-widgets-before", log_ms=110, dma_largest=4096)])
                        if run.name != "alarm-open" or failure != "first_open_memory_unconfirmed":
                            dma = 0 if run.name == "alarm-open" and failure == "internal_dma_unavailable" else 2944
                            phases.append(dict(phase=widget + "-widgets-after", log_ms=120, dma_largest=dma))
                    resumed = dict(completed_px=129600, requested_px=129600,
                                   completed_tiles=6, requested_tiles=6, skipped_tiles=0)
                    if run.name == "menu-back" and failure == "home_first_frame_unconfirmed":
                        resumed["skipped_tiles"] = 1
                    return dict(result="observed", device_id=DEVICE, app_elf_sha256=APP, boot_id=BOOT,
                                samples=[dict(page=dict(value="home"), application=dict(value="idle", phase="settled"))],
                                display_errors=0, uncompleted_tiles=0, home_refresh_tiles=42,
                                touch=dict(completion=dict(log_ms=100)), heap_phases=phases,
                                resumed_frame=resumed)

                with (patch.object(display, "open_observation_port"),
                      patch.object(display, "capture_observation", side_effect=capture)):
                    result = display.run_install_regression(Path(temp), plan_id="plan", hello=hello,
                                                            require_install_boot=True, frame_timing=True, suite="tools")
                report = json.loads(Path(result["report"]).read_bytes())
                memo = next(row for row in report["steps"] if row["step"] == "memo-open")
                self.assertEqual(memo["first_open_memory"]["before"]["dma_largest"], 4096)
                if failure is None:
                    self.assertEqual(report["result"], "passed")
                    self.assertEqual(report["steps"][-1]["step"], "reminder-return-idle")
                else:
                    step = "menu-back" if failure == "home_first_frame_unconfirmed" else "alarm-open"
                    self.assertEqual((result["failed_step"], result["reason"]), (step, failure))
                    if failure == "first_open_memory_unconfirmed":
                        self.assertEqual(report["steps"][-1]["missing_memory_phases"], ["after"])

    def test_native_adapter_uses_existing_input_and_session(self):
        root = display.ROOT
        spec = importlib.util.spec_from_file_location("display_lab_compiler", root / "scripts/test-expression-e1-26-cpp.py")
        helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        compiler = helper.find_compiler()
        self.assertIsNotNone(compiler, "C++17 compiler required")
        command, kind = compiler
        main = root / "firmware/body/main"
        with tempfile.TemporaryDirectory(prefix="display-lab-", dir=root / "tmp") as temp:
            temp = Path(temp)
            (temp / "sdkconfig.h").write_text("#pragma once\n", encoding="ascii")
            variant = layout.load_layout()
            variant["tool_ui"]["clock"].update(action_y=250, action_width=100)
            (temp / layout.HEADER).write_text(
                layout.header_text(layout.parse_layout(json.dumps(variant))), encoding="ascii")
            exe = temp / "display-lab.exe"
            result = subprocess.run(command + (["c++"] if kind == "zig-c++" else []) + [
                "-std=c++17", "-Wall", "-Wextra", "-Werror", "-I", str(temp), "-I", str(main),
                "-I", str(main / "boards/esp_vocat"), str(root / "tests/cpp/studio_display_lab_test.cc"),
                "-o", str(exe)], cwd=root, capture_output=True, text=True, timeout=180)
            self.assertEqual(result.returncode, 0, result.stderr)
            subprocess.run([str(exe)], check=True, timeout=15)

            widget = temp / "widget"
            widget.mkdir()
            for suffix in ("h", "inc"):
                (widget / f"deskbot_frame_timing.{suffix}").write_bytes(
                    (main / "boards/esp_vocat" / f"studio_frame_timing.{suffix}").read_bytes())
            exe = temp / "frame-timing.exe"
            if kind == "zig-c++":
                c_command = command + ["cc"]
            else:
                c_compiler = os.environ.get("DESKBOT_CC") or shutil.which("cc")
                self.assertTrue(c_compiler, "C compiler required for the frame timing C test")
                c_command = [c_compiler]
            result = subprocess.run(c_command + [
                "-std=c11", "-Wall", "-Wextra", "-Werror", "-I", str(temp),
                str(root / "tests/cpp/frame_timing_test.c"),
                str(root / "tests/cpp/frame_timing_voice_gaze_stub.c"), "-o", str(exe)],
                cwd=root, capture_output=True, text=True, timeout=180)
            self.assertEqual(result.returncode, 0, result.stderr)
            subprocess.run([str(exe)], check=True, timeout=15)
