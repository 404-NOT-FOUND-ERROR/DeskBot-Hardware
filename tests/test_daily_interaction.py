"""Replay overlapping hardware and cloud inputs through the production player."""

from tests import test_layered_runtime


ENTRY, BODY, EXIT = 2, 3, 4
MENU = 1
FULL_FRAME = 360 * 360


class DailyInteractionTests(test_layered_runtime.LayeredRuntimeHarness):
    daily_inputs = True

    def play(self, **steps):
        commands = []
        checkpoints = {}
        for name, segment in steps.items():
            commands.extend(segment.split(","))
            checkpoints[name] = len(commands) - 1
        rows = self.run_player(",".join(commands))
        self.assertEqual(len(rows), len(commands))
        return {name: rows[index] for name, index in checkpoints.items()}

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
