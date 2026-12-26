"""Replay overlapping hardware and cloud inputs through the production player."""

import json
import tempfile
from pathlib import Path

from protocol import studio_resource_package
from tests import test_layered_runtime

ROOT = test_layered_runtime.ROOT

ENTRY, BODY, EXIT = 2, 3, 4
MENU = 1
FULL_FRAME = 360 * 360


class DailyInteractionTests(test_layered_runtime.LayeredRuntimeHarness):
    daily_inputs = True

    def play(self, *, fixture=None, **steps):
        commands = []
        checkpoints = {}
        for name, segment in steps.items():
            commands.extend(segment.split(","))
            checkpoints[name] = len(commands) - 1
        rows = self.run_player(",".join(commands), fixture=fixture)
        self.assertEqual(len(rows), len(commands))
        return {name: rows[index] for name, index in checkpoints.items()}

    def test_first_touch_selects_a_short_reaction_and_second_touch_continues_it(self):
        for random, emotion in enumerate(("happy", "winking", "embarrassed")):
            with self.subTest(emotion=emotion):
                touch = self.play(
                    first=f"idle,tick,touch-random:{random},touch-down,app-pump,wait:320,tick",
                    second="touch-up,wait:240,touch-down,app-pump,tick",
                    completed="touch-up,wait:3000,tick,wait:400,tick",
                )
                expected = self.play(
                    first=f"idle,tick,replay:{emotion},wait:320,tick",
                    second="wait:240,tick",
                    completed="wait:3000,tick,wait:400,tick",
                )
                for step, row in touch.items():
                    self.assertEqual(row["frame_hash"], expected[step]["frame_hash"])
                    self.assertEqual((row["application"], row["wake_requests"], row["touch_reports"]),
                                     ("idle", 0, 0))
                self.assertEqual(touch["first"]["phase"], BODY)
                self.assertEqual(touch["second"]["phase"], BODY)
                self.assertGreater(touch["second"]["cursor"], touch["first"]["cursor"])
                self.assertEqual(touch["completed"]["phase"], BODY)

    def test_touch_response_returns_to_idle_for_legacy_role_packages(self):
        parser, _ = studio_resource_package.load_legacy_tools()
        for package, phase in (("original-role", "single"), ("package", "entry")):
            with self.subTest(package=package), tempfile.TemporaryDirectory(dir=self.out) as temporary:
                fixture = Path(temporary)
                image = ROOT / "artifacts/airboat-role-20261121" / package / "assets-8m.bin"
                raw = studio_resource_package.extract_package(image.read_bytes(), 0x800000)
                members = parser.parse_package_bytes(raw, modern=False)["members"]
                for name, data in members.items():
                    (fixture / name).write_bytes(data)
                expressions = json.loads(members["deskbot-roles.json"])["roles"][0]["expressions"]
                reaction = expressions["happy"]["resources"]
                neutral = expressions["neutral"]["resources"][phase]["resource_id"]

                steps = dict(
                    idle="neutral,finish",
                    first="touch-random:0,touch-down,app-pump,tick",
                    second="touch-up,wait:240,touch-down,app-pump,tick",
                    body="touch-up,finish",
                )
                if phase == "entry":
                    steps.update(exit="finish", standby="finish")
                else:
                    steps.update(standby="finish")
                rows = self.play(fixture=fixture, **steps)
                self.assertTrue(rows["idle"]["loaded"])
                self.assertEqual(rows["first"]["source"], reaction[phase]["resource_id"])
                self.assertTrue(rows["first"]["playing"])
                self.assertEqual(rows["second"]["plays"], rows["first"]["plays"])
                self.assertGreater(rows["second"]["cursor"], rows["first"]["cursor"])
                if phase == "entry":
                    self.assertEqual(rows["body"]["source"], reaction["loop"]["resource_id"])
                    self.assertEqual(rows["exit"]["source"], reaction["exit"]["resource_id"])
                self.assertEqual(rows["standby"]["source"], neutral)
                self.assertEqual(rows["standby"]["phase"], ENTRY if phase == "entry" else 5)
                for row in rows.values():
                    self.assertEqual((row["application"], row["wake_requests"], row["touch_reports"]),
                                     ("idle", 0, 0))

                wake = self.play(fixture=fixture, wake=(
                    "neutral,finish,touch-down,touch-up,app-pump,wait:240,touch-down,touch-up,"
                    "wait:240,touch-down,app-pump"
                ))["wake"]
                self.assertEqual((wake["application"], wake["wake_requests"], wake["touch_reports"]),
                                 ("listening", 1, 1))

    def test_touch_response_respects_menu_sleep_overlay_and_dialogue(self):
        for before, after in (
            ("menu-on", "app-pump,menu-off"),
            ("sleep-on", "app-pump"),
            ("overlay-on", "app-pump"),
            ("touch-up", "menu-on,menu-off,app-pump"),
            ("manual-listen", "app-pump"),
        ):
            with self.subTest(owner=before, change=after):
                touch = self.play(end=f"idle,tick,{before},touch-down,{after},wait:320,tick")["end"]
                idle = self.play(end=f"idle,tick,{before},touch-up,{after},wait:320,tick")["end"]
                self.assertEqual(touch["frame_hash"], idle["frame_hash"])
                self.assertEqual(touch["touch_reports"], 0)
                if before == "sleep-on":
                    wake_touch = self.play(
                        end=f"idle,tick,{before},touch-down,{after},wait:320,tick,sleep-off,touch-up,wait:320,tick"
                    )["end"]
                    wake_idle = self.play(
                        end=f"idle,tick,{before},touch-up,{after},wait:320,tick,sleep-off,touch-up,wait:320,tick"
                    )["end"]
                    self.assertEqual(wake_touch["frame_hash"], wake_idle["frame_hash"])
                if before == "overlay-on":
                    dismiss_touch = self.play(
                        end=f"idle,tick,{before},touch-down,{after},wait:320,tick,overlay-off,touch-up,wait:320,tick"
                    )["end"]
                    dismiss_idle = self.play(
                        end=f"idle,tick,{before},touch-up,{after},wait:320,tick,overlay-off,touch-up,wait:320,tick"
                    )["end"]
                    self.assertEqual(dismiss_touch["frame_hash"], dismiss_idle["frame_hash"])

    def test_touch_wakes_once_and_leaves_an_active_dialogue_in_control(self):
        rows = self.play(
            two_taps="idle,tick,touch-down,touch-up,wait:400,touch-down,touch-up,wait:400",
            wake="touch-down,app-pump",
            listening="wait:320,tick",
            queued_reply="tts-start,llm:happy",
            reply="app-pump,wait:320,tick",
            touched_while_speaking="touch-up,touch-down,touch-up,wait:400,touch-down,touch-up,wait:400,touch-down,app-pump",
            follow_up="touch-up,tts-stop,app-pump,wait:320,tick",
            touched_while_listening="touch-down,touch-up,wait:400,touch-down,touch-up,wait:400,touch-down,app-pump",
            standby="audio-closed,app-pump,wait:320,tick",
        )
        self.assertEqual((rows["two_taps"]["application"], rows["two_taps"]["touch_reports"]), ("idle", 0))
        self.assertEqual((rows["wake"]["touch_reports"], rows["wake"]["wake_requests"]), (1, 1))
        self.assertEqual(rows["wake"]["last_touch_ms"], 840)
        self.assertEqual(rows["listening"]["display_event"], "listening")
        self.assertEqual(rows["queued_reply"]["application"], "listening")
        self.assertEqual((rows["reply"]["application"], rows["reply"]["display_event"]), ("speaking", "speaking"))
        self.assertEqual(rows["reply"]["phase"], BODY)
        self.assertNotEqual(rows["reply"]["frame_hash"], rows["listening"]["frame_hash"])
        touched = rows["touched_while_speaking"]
        self.assertEqual((touched["application"], touched["wake_requests"], touched["touch_reports"]), ("speaking", 1, 2))
        self.assertEqual(touched["abort_requests"], 0)
        self.assertEqual(touched["cursor"], rows["reply"]["cursor"])
        self.assertEqual(touched["frame_hash"], rows["reply"]["frame_hash"])
        self.assertEqual(rows["follow_up"]["application"], "listening")
        self.assertEqual(rows["follow_up"]["frame_hash"], rows["listening"]["frame_hash"])
        touched = rows["touched_while_listening"]
        self.assertEqual((touched["application"], touched["wake_requests"], touched["touch_reports"]), ("listening", 1, 3))
        self.assertTrue(touched["audio_open"])
        self.assertEqual((rows["standby"]["application"], rows["standby"]["display_event"]), ("idle", "idle"))
        self.assertFalse(rows["standby"]["audio_open"])
        self.assertTrue(rows["standby"]["playing"])

    def test_delayed_touch_is_observed_once_but_cannot_reopen_a_conversation(self):
        taps = "touch-down,touch-up,wait:150,touch-down,touch-up,wait:150,touch-down,touch-up"
        for change in ("menu-on,menu-off", "wait:1501", "menu-on-open", "slow-open"):
            with self.subTest(change=change):
                rows = self.play(old="idle,tick," + taps + "," + change + ",app-pump",
                                 fresh="menu-off,wait:1600," + taps + ",app-pump")
                self.assertEqual((rows["old"]["touch_reports"], rows["old"]["wake_requests"]), (1, 0))
                self.assertFalse(rows["old"]["audio_open"])
                self.assertEqual(rows["old"]["application"], "idle")
                self.assertEqual((rows["fresh"]["touch_reports"], rows["fresh"]["wake_requests"]), (2, 1))
        current = self.play(end="idle,manual-listen," + taps + ",app-pump")["end"]
        self.assertEqual((current["application"], current["touch_reports"], current["wake_requests"]),
                         ("listening", 1, 0))
        self.assertEqual(current["audio_closes"], 0)

    def test_pending_reminder_never_interrupts_or_waits_out_an_active_turn(self):
        rows = self.play(speaking="idle,manual-listen,app-pump,tts-start,app-pump",
                         timer="timer-due,timer-due,app-pump",
                         alarm="alarm-due,dismiss,audio-closed,app-pump",
                         restored="dismiss,app-pump")
        self.assertEqual((rows["timer"]["chimes"], rows["timer"]["application"]), (1, "speaking"))
        self.assertEqual((rows["timer"]["abort_requests"], rows["timer"]["audio_closes"]), (0, 0))
        self.assertEqual((rows["alarm"]["chimes"], rows["alarm"]["wake_requests"]), (2, 0))
        self.assertTrue(rows["restored"]["home"])
        ended = self.play(end="idle,manual-listen,app-pump,audio-closed,timer-due,app-pump")["end"]
        self.assertEqual((ended["application"], ended["chimes"], ended["wake_requests"]), ("idle", 1, 0))

    def test_stopped_replaced_and_expired_reminders(self):
        for change, sounds in (("dismiss", 0), ("wait:5001", 1), ("stop-on-open", 1),
                               ("stop-on-chime", 1), ("slow-open", 1), ("menu-on", 0)):
            with self.subTest(change=change):
                end = self.play(end="idle,timer-due," + change + ",app-pump,app-pump")["end"]
                self.assertEqual((end["wake_requests"], end["chimes"], end["application"]), (0, sounds, "idle"))
                self.assertFalse(end["audio_open"])
        rows = self.play(queued="idle,alarm-due,alarm-due,timer-due,timer-due",
                         active="cancel-alarm,app-pump", finished="dismiss,app-pump")
        self.assertEqual((rows["queued"]["reminder"], rows["queued"]["queued_reminders"]), (0, 1))
        self.assertEqual((rows["active"]["reminder"], rows["active"]["wake_requests"], rows["active"]["chimes"]), (2, 1, 1))
        self.assertTrue(rows["finished"]["home"])
        self.assertEqual(rows["finished"]["reminder"], -1)

    def test_reminder_can_be_stopped_while_chime_uses_a_preexisting_channel(self):
        rows = self.play(ready="idle,manual-listen,app-pump,tts-start,app-pump,tts-stop,app-pump",
                         stopped="timer-due,stop-on-chime,app-pump,app-pump")
        self.assertTrue(rows["ready"]["audio_open"])
        self.assertEqual((rows["stopped"]["chimes"], rows["stopped"]["wake_requests"]), (1, 0))
        self.assertEqual(rows["stopped"]["audio_closes"], 0)
        self.assertTrue(rows["stopped"]["home"])

    def test_touch_window_includes_the_boundary_and_restarts_after_it(self):
        for elapsed in (1500, 1501):
            with self.subTest(elapsed=elapsed):
                rows = self.play(
                    third=f"touch-down,wait:750,touch-down,wait:{elapsed-750},touch-down,app-pump",
                    next_two="wait:500,touch-down,wait:500,touch-down,app-pump",
                )
                self.assertEqual(rows["third"]["wake_requests"], int(elapsed == 1500))
                self.assertEqual(rows["next_two"]["wake_requests"], 1)
                self.assertEqual(rows["next_two"]["touch_reports"], 1)
                self.assertEqual(rows["next_two"]["last_touch_ms"], 1500 if elapsed == 1500 else 2501)

    def test_menu_holds_pixels_while_dialogue_and_dock_events_compete(self):
        rows = self.play(
            speaking="idle,tick,touch-down,wait:200,touch-down,wait:200,touch-down,app-pump,"
                     "tts-start,llm:happy,app-pump,wait:320,tick",
            menu="menu-on,base-alive,tick",
            update="llm:sad,app-pump,wait:600,tick",
            first_home="menu-off,tick",
            latest_expression="wait:280,tick",
            listening="tts-stop,app-pump,wait:320,tick",
        )
        for name in ("menu", "update"):
            with self.subTest(step=name):
                row = rows[name]
                self.assertTrue(row["base_online"])
                self.assertEqual((row["application"], row["blocked"]), ("speaking", MENU))
                self.assertFalse(row["playing"])
                self.assertEqual((row["dirty_pixels"], row["cursor"]), (0, 0))
                self.assertEqual(row["frame_hash"], rows["speaking"]["frame_hash"])
        self.assertEqual(rows["first_home"]["application"], "speaking")
        self.assertTrue(rows["first_home"]["playing"])
        self.assertEqual(rows["first_home"]["dirty_pixels"], FULL_FRAME)
        sad = self.play(body="idle,tick,replay:sad,wait:320,tick")["body"]
        self.assertEqual(rows["latest_expression"]["phase"], BODY)
        self.assertNotEqual(sad["frame_hash"], rows["speaking"]["frame_hash"])
        self.assertEqual(rows["latest_expression"]["frame_hash"], sad["frame_hash"])
        self.assertEqual(rows["listening"]["application"], "listening")

    def test_dock_replays_only_on_the_next_online_edge(self):
        rows = self.play(
            hidden="idle,tick,menu-on,base-alive,wait:800,tick",
            first_home="menu-off,tick",
            playing="wait:320,tick",
            repeated_heartbeat="base-alive",
            boundary="wait:1000,base-check",
            expired="wait:1,base-check,base-check",
            reconnected="base-alive",
            replayed="wait:320,tick",
        )
        self.assertTrue(rows["hidden"]["base_online"])
        self.assertFalse(rows["hidden"]["playing"])
        self.assertEqual(rows["hidden"]["dirty_pixels"], 0)
        self.assertEqual(rows["first_home"]["dirty_pixels"], FULL_FRAME)
        self.assertEqual(rows["playing"]["phase"], BODY)
        self.assertEqual(rows["repeated_heartbeat"]["phase"], BODY)
        self.assertEqual(rows["repeated_heartbeat"]["cursor"], rows["playing"]["cursor"])
        self.assertTrue(rows["boundary"]["base_online"])
        self.assertFalse(rows["expired"]["base_online"])
        self.assertEqual(rows["expired"]["base_disconnects"], 1)
        self.assertTrue(rows["reconnected"]["base_online"])
        self.assertEqual((rows["reconnected"]["phase"], rows["reconnected"]["cursor"]), (ENTRY, 0))
        self.assertEqual(rows["replayed"]["phase"], BODY)
        insert = self.play(body="idle,tick,replay:insert,wait:320,tick")["body"]
        self.assertEqual(rows["replayed"]["frame_hash"], insert["frame_hash"])

    def test_manual_dialogue_can_finish_with_menu_open(self):
        rows = self.play(
            listening="idle,tick,manual-listen,app-pump,wait:320,tick",
            speaking="tts-start,llm:happy,app-pump,wait:320,tick",
            finished="menu-on,tts-stop,app-pump,wait:1000,tick",
            home="menu-off,tick",
            settled="wait:320,tick",
        )
        self.assertEqual(rows["listening"]["application"], "listening")
        self.assertEqual(rows["speaking"]["application"], "speaking")
        self.assertEqual((rows["finished"]["application"], rows["finished"]["phase"]), ("idle", EXIT))
        self.assertFalse(rows["finished"]["playing"])
        self.assertEqual(rows["finished"]["dirty_pixels"], 0)
        self.assertEqual(rows["home"]["dirty_pixels"], FULL_FRAME)
        self.assertTrue(rows["settled"]["playing"])
        self.assertEqual((rows["settled"]["display_event"], rows["settled"]["phase"]), ("idle", BODY))

    def test_speech_timeout_waits_for_progress_then_allows_a_new_dialogue(self):
        rows = self.play(
            start="idle,manual-listen,app-pump,tts-start,app-pump",
            ongoing="wait:29000,speech-progress,wait:29000,check-speech",
            timed_out="wait:1000,check-speech",
            stale_start="tts-start,app-pump",
            redial="manual-listen,app-pump",
            finish="tts-start,app-pump,tts-stop,app-pump",
        )
        self.assertEqual(rows["ongoing"]["application"], "speaking")
        self.assertEqual(rows["timed_out"]["application"], "idle")
        self.assertFalse(rows["timed_out"]["audio_open"])
        self.assertEqual(rows["timed_out"]["audio_closes"], 1)
        self.assertTrue(rows["timed_out"]["notified_peer"])
        self.assertEqual(rows["stale_start"]["application"], "idle")
        self.assertEqual(rows["redial"]["application"], "listening")
        self.assertEqual(rows["finish"]["application"], "idle")

    def test_late_controls_and_disconnect_from_previous_session_leave_new_listening_alone(self):
        rows = self.play(
            previous="idle,manual-listen,app-pump,tts-start,audio-closed",
            redial="redial,app-pump",
            resume="tts-start,app-pump",
        )
        self.assertFalse(rows["previous"]["audio_open"])
        self.assertEqual(rows["redial"]["application"], "listening")
        self.assertTrue(rows["redial"]["audio_open"])
        self.assertEqual(rows["resume"]["application"], "speaking")
