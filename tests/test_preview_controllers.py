"""Compare native firmware behavior with the actual standalone browser module."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "firmware/body/main/boards/esp_vocat/customer_ui"


class PreviewControllerTests(unittest.TestCase):
    def test_shared_inputs_match_native_and_wasm(self):
        # Each row is a public browser operation, the matching production entry and
        # the expected user-visible result (None for void commands).
        trace = [
            ("interaction(0,1,1,1,1500,1,0)", "Decide(Event::Reaction,{0,1,1,true},{1500,1,1,true})", 1),
            ("interaction(1,1,1,1,1500,1,0)", "Decide(Event::Touch,{0,1,1,true},{1500,1,1,true})", 2),
            ("interaction(1,1,1,1,1501,1,0)", "Decide(Event::Touch,{0,1,1,true},{1501,1,1,true})", 0),
            ("interaction(1,1,2,1,200,1,0)", "Decide(Event::Touch,{0,1,1,true},{200,1,2,true})", 0),
            ("interaction(2,1,1,1,5000,1,0)", "Decide(Event::Reminder,{0,1,1,false},{5000,1,1,false})", 4),
            ("interaction(2,1,1,1,5001,1,0)", "Decide(Event::Reminder,{0,1,1,false},{5001,1,1,false})", 3),
            ("interaction(2,0,0,1,100,1,0)", "Decide(Event::Reminder,{0,1,0,false},{100,1,0,false})", 3),
            ("interaction(2,1,0,1,200,1,1)", "StillOwned(Event::Reminder,{0,1,1,false},{200,1,0,false})", 1),
            ("interaction(2,1,0,1,200,0,1)", "StillOwned(Event::Reminder,{0,1,1,false},{200,1,0,false},false)", 0),
            ("interaction(1,1,0,2,200,1,1)", "StillOwned(Event::Touch,{0,1,1,true},{200,2,0,true})", 0),
            ("interaction(1,1,0,1,1501,1,1)", "StillOwned(Event::Touch,{0,1,1,true},{1501,1,0,true})", 0),
            ("battery(74,150,8,100)", "deskbot_battery::Decode(0x220,3800,8,150,74,0).charging", 1),
            ("battery(100,1,520,0)", "deskbot_battery::Decode(0x220,3800,520,1,100,0).charging", 0),
            ("battery(0,0,8,5001)", "deskbot_battery::Decode(0x220,3800,8,0,0,0).Fresh(5001000) ? 0 : -1", -1),
            ("timerPrepare(1)", "timer.Prepare(1)", None),
            ("timerControl(4294966795,1,0)", "timer.Control(4294966795u,1,false)", 0),
            ("timerRemaining(499)", "timer.Remaining(499)", 59000),
            ("timerControl(499,1,0)", "timer.Control(499,1,false)", 0),
            ("timerRemaining(60499)", "timer.Remaining(60499)", 59000),
            ("timerControl(60499,1,0)", "timer.Control(60499,1,false)", 0),
            ("timerControl(119499,1,0)", "timer.Control(119499,1,false)", 1),
            ("timerDue(119500)", "timer.FinishIfDue(119500)", 0),
            ("timerPhase()", "timer.phase", 3),
            ("timerSnooze(120000)", "timer.Prepare(kSnoozeMinutes); timer.Start(120000)", None),
            ("timerRemaining(120000)", "timer.Remaining(120000)", 300000),
            ("timerControl(120001,25,1)", "timer.Control(120001,25,true)", 0),
            ("timerDue(420000)", "timer.FinishIfDue(420000)", 0),
            ("nextDay(480,480,100,-1,0)", "NextDay(480,480,100)", 1),
            ("nextDay(480,480,100,-1,1)", "NextDay(480,480,100,-1,true)", 0),
            ("nextDay(480,470,100,100,1)", "NextDay(480,470,100,100,true)", 1),
            ("alarmCount()", "kAlarmCount", 2),
            ("alarmEdit(0,480,1,0)", "daily.Edit(480,true,false,0)", None),
            ("alarmPoll(0,1,12,480,0)", "daily.Poll(1,12,480)", 0),
            ("alarmPoll(0,1800000000,12,480,0)", "daily.Poll(1800000000,12,480)", 1),
            ("alarmPoll(0,1800000001,12,480,0)", "daily.Poll(1800000001,12,480)", 0),
            ("alarmSnooze(0,1800000002)", "daily.Snooze(1800000002)", 1),
            ("alarmRepeat(0,1,1800086400)", "daily.ChangeRepeat(true,1800086400)", None),
            ("alarmLater(0)", "daily.snooze_at", 1800000302),
            ("alarmPoll(0,1800000302,12,485,0)", "daily.Poll(1800000302,12,485)", 2),
            ("alarmNext(0)", "daily.next_at", 1800086400),
            ("alarmPoll(0,1800086400,13,480,0)", "daily.Poll(1800086400,13,480)", 1),
            ("alarmActive(0)", "daily.Active()", 0),
            # Changing mode keeps the spent alarm off. Explicitly rearming it
            # in the same minute starts a fresh daily schedule, which rings once.
            ("alarmRepeat(0,0,0)", "daily.ChangeRepeat(false,0)", None),
            ("alarmActive(0)", "daily.Active()", 0),
            ("alarmPoll(0,1800086401,13,480,0)", "daily.Poll(1800086401,13,480)", 0),
            ("alarmEdit(0,480,1,0)", "daily.Edit(480,true,false,0)", None),
            ("alarmPoll(0,1800086402,13,480,0)", "daily.Poll(1800086402,13,480)", 1),
            ("alarmPoll(0,1800086403,13,480,0)", "daily.Poll(1800086403,13,480)", 0),
            ("alarmSnooze(0,1)", "daily.Snooze(1)", 0),
            ("alarmOnce(1)", "alarms[1].once", 1),
            ("cupInit(2,8,1)", "cups.Restore(1)", 1),
            ("cupPress(1,50,60)", "cups.Press(Action::Add,50,60)", None),
            ("cupMove(59,60)", "cups.Move(59,60)", None),
            ("cupClick(1,50,60)", "cups.ShortClick(Action::Add,50,60)", 0),
            ("cupPress(1,50,60)", "cups.Press(Action::Add,50,60)", None),
            ("cupClick(1,58,60)", "cups.ShortClick(Action::Add,58,60)", 1),
            ("cupClick(1,58,60)", "cups.ShortClick(Action::Add,58,60)", 0),
            ("cupPress(1,50,60)", "cups.Press(Action::Add,50,60)", None),
            ("cupClick(1,50,60)", "cups.ShortClick(Action::Add,50,60)", 0),
            ("cupPress(0,50,60)", "cups.Press(Action::Undo,50,60)", None),
            ("cupCancel()", "cups.Cancel()", None),
            ("cupClick(0,50,60)", "cups.ShortClick(Action::Undo,50,60)", 0),
            ("cups()", "cups.Cups()", 2),
        ]
        builder = runpy.run_path(str(ROOT / "scripts/build-preview-wasm.py"))
        native = [
            '#include "interaction_policy.h"', '#include "../battery_state.h"',
            'using namespace deskbot_interaction;',
            '#include "clock_state.h"', '#include "sip_counter.h"', '#include <cstdio>',
            'int main() { using namespace deskbot_clock; using deskbot_sip::Action;',
            'Countdown timer; auto alarms = kDefaultAlarms; auto& daily = alarms[0];',
            'deskbot_sip::Counter cups(2,8);',
        ]
        for _, statement, expected in trace:
            native.append(statement + ';' if expected is None else
                          'std::printf("%lld\\n", static_cast<long long>(' + statement + '));')
        native.append('}')
        js = """
const data = require('fs').readFileSync(process.argv[1]);
const moduleBytes = new WebAssembly.Module(data);
const controls = new WebAssembly.Instance(moduleBytes).exports;
controls._initialize?.();
const results = [""" + ','.join('controls.' + call for call, _, _ in trace) + """];
process.stdout.write(JSON.stringify(results));
"""
        scratch = ROOT / "tmp"
        scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            out = Path(folder)
            wasm = out / "tools.wasm"
            builder["build"](wasm, target="tools")
            cc = out / "trace.cc"
            cc.write_text('\n'.join(native), encoding='utf-8')
            exe = out / "trace.exe"
            compiler, kind = runpy.run_path(str(ROOT / "scripts/test-expression-e1-26-cpp.py"))["find_compiler"]()
            subprocess.run([*compiler, *(["c++"] if kind == "zig-c++" else []), "-std=c++17",
                            "-I", str(UI), str(cc), "-o", str(exe)], check=True, timeout=180)
            readings = list(map(int, subprocess.check_output([str(exe)], timeout=10).splitlines()))
            results = json.loads(subprocess.check_output(["node", "-e", js, str(wasm)], timeout=15))
        self.assertEqual(readings, [v for _, _, v in trace if v is not None])
        self.assertEqual(len(results), len(trace))
        for (call, _, expected), actual in zip(trace, results):
            self.assertEqual(actual, expected, call)
