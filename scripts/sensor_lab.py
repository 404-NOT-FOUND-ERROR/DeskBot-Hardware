"""Capture one IMU, Wi-Fi CSI, or ESP-NOW encounter window on a matching USB build."""

import argparse
from collections import defaultdict
import json
from math import hypot, sqrt
from pathlib import Path
import re
import sys
from statistics import fmean, pstdev
from time import monotonic, sleep
from uuid import uuid4

from protocol import studio_sensor_lab as contract
from protocol import studio_usb_session as session
from protocol.body_console_observation import ANSI
from protocol.device_link import FRESH_MS
from protocol.studio_timing import REQUEST_TIMEOUT_MS
from scripts.build_log import new_run, write_json
from scripts.display_menu_observation import LOG, Observation, open_observation_port


BASE_FIELDS = "internal_free dma_largest"


def summarize(mode, rows):
    if not rows:
        return {"count": 0}
    times = [row["t_ms"] for row in rows]
    intervals = [later - earlier for earlier, later in zip(times, times[1:])]
    result = {
        "count": len(rows),
        "effective_hz": round(1000 / fmean(intervals), 2) if intervals else None,
        "largest_gap_ms": max(intervals, default=None),
    }
    if mode == "imu":
        gravity = [hypot(row["ax"], row["ay"], row["az"]) / 8192 for row in rows]
        rotation = [hypot(row["gx"], row["gy"], row["gz"]) * 500 / 32768 for row in rows]
        result.update(accel_norm_mean_g=round(fmean(gravity), 3),
                      accel_norm_peak_deviation_g=round(max(abs(value - 1) for value in gravity), 3),
                      gyro_norm_peak_dps=round(max(rotation), 2))
    elif mode == "peer":
        peers = defaultdict(list)
        for row in rows:
            peers[row["peer"]].append(row["rssi"])
        result["by_peer"] = {
            peer: dict(count=len(levels), min_rssi_dbm=min(levels), max_rssi_dbm=max(levels),
                       mean_rssi_dbm=round(fmean(levels), 1))
            for peer, levels in sorted(peers.items())
        }
    else:
        # Radio formats can have different CSI gains. Compare within each format.
        formats = defaultdict(list)
        for row in rows:
            formats[row["format"]].append(row)
        result["by_format"] = {}
        for kind, group in sorted(formats.items()):
            amplitude = [sqrt(fmean(row[key] for key in contract.CSI_POWER_FIELDS)) for row in group]
            mean = fmean(amplitude)
            result["by_format"][kind] = {
                "count": len(group), "mean_rssi_dbm": round(fmean(row["rssi"] for row in group), 1),
                "relative_amplitude_stddev": round(pstdev(amplitude) / mean, 3) if mean else None,
            }
            if all("agc" in row and "fft" in row for row in group):
                gains = defaultdict(list)
                for row, value in zip(group, amplitude):
                    gains[row["agc"], row["fft"]].append(value)
                result["by_format"][kind]["gain_states"] = [
                    dict(agc=agc, fft=fft, count=len(values),
                         relative_amplitude_stddev=round(pstdev(values) / fmean(values), 3)
                         if fmean(values) else None)
                    for (agc, fft), values in sorted(gains.items())
                ]
                result["by_format"][kind]["gain_transitions"] = sum(
                    (left["agc"], left["fft"]) != (right["agc"], right["fft"])
                    for left, right in zip(group, group[1:])
                )
    return result


class SensorObservation(Observation):
    def __init__(self, evidence, *, mode, expected_app, **kwargs):
        super().__init__(evidence, expected_app=expected_app, **kwargs)
        self.mode = mode
        self.request_id = None
        self.sent_at = None
        self.receipt = None
        self.begin = None
        self.end = None
        self.display_count_at_end = None
        self.probe = []
        self.stages = []
        self.rows = []
        self.invalid_sensor_lines = 0
        self.numbered = False
        self.csi_rows = {}
        self.live_sequences = set()
        self.replay_sequences = set()

    def next_frame(self, now):
        if self.request_id and not self.receipt:
            return None
        if (not self.request_id and self.client and self.client.session_id and self.hello
                and not self.firmware_changed and now >= self.next_query
                and now - int(self.hello_time * 1000) < FRESH_MS):
            state = self.client.snapshot(now)["state"]
            if (state and not self.client._pending and state["application"]["value"] == "idle"
                    and state["page"]["value"] == "home"):
                self.request_id = "sensor-" + uuid4().hex
                self.sent_at = now
                self.next_query = now + 1000
                return session.encode_request(
                    operation=contract.start_operation(self.mode), request_id=self.request_id,
                    target_id=self.client.target_id, boot_id=self.client.boot_id,
                    client_nonce=self.client.nonce, session_id=self.client.session_id,
                )
        return super().next_frame(now)

    def _reply(self, message):
        if not self.request_id or self.request_id not in message or self.firmware_changed:
            return super()._reply(message)
        if self.receipt:
            return
        try:
            value = session.validate_reply(json.loads(message, object_pairs_hook=session._unique))
            prior = self.last_reply
            if (not prior or value["request_id"] != self.request_id
                    or value["target_id"] != self.client.target_id or value["boot_id"] != self.client.boot_id
                    or value["sequence"] <= prior["sequence"] or value["at_ms"] < prior["at_ms"]
                    or int(self.clock() * 1000) - self.sent_at >= REQUEST_TIMEOUT_MS
                    or (value["state"] != "rejected" and
                        (value["state"], value["reason"], value["session_id"]) !=
                        ("ready", "sensor_started", self.client.session_id))):
                raise ValueError("uncorrelated_sensor_receipt")
        except (ValueError, RecursionError):
            self.notes.add("ignored_uncorrelated_sensor_receipt")
            return
        self.receipt = self.last_reply = value

    def _line(self, raw):
        super()._line(raw)
        if not self.request_id or self.firmware_changed or b" SensorLab: " not in raw:
            return
        matched = LOG.fullmatch(ANSI.sub(b"", raw))
        if not matched:
            if f"id={self.request_id} ".encode("ascii") in raw:
                self.invalid_sensor_lines += 1
                self._log("SensorLabMalformed", ANSI.sub(b"", raw).decode("ascii", errors="replace"), "-")
            return
        level, tick, tag, message = matched.groups()
        if level != b"I" or tag != b"SensorLab":
            return
        kind, _, rest = message.decode("ascii", errors="replace").partition(" ")
        identifier, _, data = rest.partition(" ")
        if identifier != f"id={self.request_id}":
            return
        try:
            self._record(kind, data, int(tick))
        except (KeyError, TypeError, ValueError):
            self.invalid_sensor_lines += 1
        self._log("SensorLab", message.decode("ascii", errors="replace"), int(tick))

    def _record(self, kind, data, tick):
        fields = [part.split("=", 1) for part in data.split()]
        row = dict(fields)
        if len(row) != len(fields):
            raise ValueError("duplicate_sample_field")
        if kind in ("sample", "replay"):
            expected = contract.CSI_NUMBERED_FIELDS if self.numbered else contract.SAMPLE_FIELDS[self.mode]
            if (not self.begin or self.end or set(row) != set(expected)
                    or kind == "replay" and not self.numbered):
                raise ValueError("sample_outside_capture")
            sample = {key: int(value) for key, value in row.items()}
            stamp = sample["t_ms"]
            if (not 0 <= stamp < self.begin["duration_ms"] or len(self.rows) >= contract.MAX_SAMPLES
                    or not self.numbered and self.rows and stamp <= self.rows[-1]["t_ms"]):
                raise ValueError("bad_sample_time")
            if self.mode == "imu":
                valid = all(-32768 <= sample[key] <= 32767 for key in contract.IMU_FIELDS[1:])
            elif self.mode == "peer":
                valid = 1 <= sample["peer"] <= 0xffffffff and -128 <= sample["rssi"] <= 0
            else:
                valid = (-128 <= sample["rssi"] <= 0 and 0 <= sample["format"] <= 3
                         and all(0 <= sample[key] <= 32768 for key in contract.CSI_POWER_FIELDS))
                if self.numbered:
                    valid = (valid and 1 <= sample["seq"] <= contract.MAX_CSI_SAMPLES
                             and 0 <= sample["agc"] <= 255 and -128 <= sample["fft"] <= 127
                             and sample["first_word_invalid"] in (0, 1))
            if not valid:
                raise ValueError("sample_out_of_range")
            if self.numbered:
                sequence = sample["seq"]
                prior = self.csi_rows.get(sequence)
                if prior is not None and prior != sample:
                    raise ValueError("conflicting_csi_replay")
                self.csi_rows[sequence] = sample
                sequences = self.replay_sequences if kind == "replay" else self.live_sequences
                sequences.add(sequence)
                self.rows = [self.csi_rows[number] for number in sorted(self.csi_rows)]
                return
            self.rows.append(sample)
            return

        if kind in ("imu_stage", "peer_stage"):
            if kind != self.mode + "_stage" or not self.begin or self.end:
                raise ValueError("stage_outside_capture")
            if set(row) != {"stage", "status"} or not re.fullmatch(r"[a-z_]{1,32}", row["stage"]):
                raise ValueError("unexpected_sensor_stage")
            status = int(row["status"])
            if self.mode == "peer":
                stage = row["stage"]
                if stage not in {"channel", "local", "init", "radio", "near", "greeting", "stop"} or any(
                        item["stage"] == stage for item in self.stages):
                    raise ValueError("unexpected_peer_stage")
                if stage in ("local", "near"):
                    valid = 1 <= status <= 0xffffffff
                elif stage == "channel":
                    valid = 1 <= status <= 14
                elif stage == "greeting":
                    valid = status in (0, 1)
                else:
                    valid = -2147483648 <= status <= 2147483647
            else:
                valid = -32768 <= status <= 32767
            if not valid:
                raise ValueError("sensor_stage_status_out_of_range")
            self.stages.append(dict(stage=row["stage"], status=status, log_ms=tick))
            return

        if kind == "begin":
            if self.begin or row.pop("mode") != self.mode:
                raise ValueError("unexpected_sensor_mode")
            numbered = row.pop("numbered", None)
            if numbered is not None:
                if self.mode != "csi" or numbered != "1":
                    raise ValueError("unexpected_sample_numbering")
                self.numbered = True
            expected = "duration_ms " + BASE_FIELDS
        elif kind == "end":
            if not self.begin or self.end:
                raise ValueError("end_outside_capture")
            reason = row.pop("reason")
            if not re.fullmatch(r"[a-z_]{1,50}", reason):
                raise ValueError("invalid_sensor_result")
            expected = "samples errors dropped " + BASE_FIELDS
        elif kind in ("sensor", "radio"):
            expected_kind = "sensor" if self.mode == "imu" else "radio"
            if kind != expected_kind or not self.begin or self.end or len(self.probe) >= 2:
                raise ValueError("probe_outside_capture")
            expected = "address chip" if kind == "sensor" else "channel"
        else:
            return
        if set(row) != set(expected.split()):
            raise ValueError("unexpected_sensor_fields")
        numeric = {key: int(value) for key, value in row.items()}
        if any(not 0 <= value <= 0xffffffff for value in numeric.values()):
            raise ValueError("sensor_field_out_of_range")
        if kind == "begin":
            if numeric["duration_ms"] != contract.duration_ms(self.mode):
                raise ValueError("unexpected_sensor_duration")
            self.begin = dict(numeric, log_ms=tick)
        elif kind == "end":
            limit = contract.MAX_CSI_SAMPLES if self.numbered else contract.MAX_SAMPLES
            if numeric["samples"] > limit:
                raise ValueError("sample_count_out_of_range")
            self.end = dict(numeric, log_ms=tick, reason=reason)
            self.display_count_at_end = len(self.display_samples)
        else:
            self.probe.append(numeric)

    def capture_status(self):
        if self.firmware_changed:
            return "device_or_boot_changed"
        if self.connection_error:
            return "usb_connection_error"
        if not self.receipt:
            return "capture_start_unconfirmed"
        if self.receipt["state"] != "ready":
            return self.receipt["reason"]
        if self.display_errors or self.uncompleted_tiles:
            return "display_regression"
        if not self.end:
            return "capture_end_unconfirmed"
        if self.invalid_sensor_lines or self.end["samples"] != len(self.rows):
            return "capture_incomplete"
        if self.numbered and (sorted(self.csi_rows) != list(range(1, self.end["samples"] + 1))
                              or any(b["t_ms"] <= a["t_ms"] for a, b in zip(self.rows, self.rows[1:]))):
            return "capture_incomplete"
        if self.end["reason"] != "completed":
            return self.end["reason"]
        if self.mode == "peer":
            stages = {row["stage"]: row["status"] for row in self.stages}
            if (not stages.get("local") or any(stages.get(name) != 0 for name in ("init", "radio", "stop"))
                    or ("near" in stages) != ("greeting" in stages)
                    or self.end["errors"] or self.end["dropped"]
                    or any(row["peer"] == stages["local"] for row in self.rows)
                    or ("near" in stages and stages["near"] not in {row["peer"] for row in self.rows})):
                return "capture_incomplete"
        elif not self.rows:
            return "no_samples"
        if not self.display_confirmed():
            return "post_capture_display_unconfirmed"
        return "completed"

    def display_confirmed(self):
        return self.display_count_at_end is not None and len(self.display_samples) > self.display_count_at_end


class ActionMarks:
    """Timestamp observer input on the device time axis using the first live read."""

    def __init__(self, keys):
        self.keys = keys
        self.origin = None
        self.times = []

    def start(self, origin):
        while self.keys.kbhit():
            self.keys.getwch()
        self.origin = origin

    def poll(self):
        if self.origin is None or len(self.times) == 2:
            return
        while self.keys.kbhit():
            key = self.keys.getwch()
            if key != str(len(self.times) + 1):
                continue
            stamp = round((monotonic() - self.origin) * 1000)
            if not 1000 <= stamp <= contract.duration_ms("csi") - 1000 or self.times and stamp <= self.times[-1]:
                continue
            self.times.append(stamp)
            print(f"动作{'开始' if key == '1' else '结束'} · {stamp / 1000:.2f} 秒", flush=True)
            if len(self.times) == 2:
                return

    def annotate(self, report):
        report["action_marks"] = {"basis": "operator_keys", "anchor": "first_live_usb_read",
                                  "interval_ms": list(self.times)}
        if report["status"] == "completed" and len(self.times) != 2:
            report["status"] = "action_marks_incomplete"


def capture(port, mode, app, label, run, *, expected_boot=None, on_started=None, marks=None):
    if marks is not None and (mode != "csi" or label not in ("near_hand", "pass")):
        raise ValueError("action_marks_require_csi_motion")
    with (run / "display.log").open("w", encoding="utf-8") as log:
        obs = SensorObservation(log, mode=mode, expected_app=app, expected_boot=expected_boot)
        try:
            with open_observation_port(port) as (device, same_port):
                obs.link("connected", port, "sensor_lab")
                deadline = monotonic() + 45
                next_check = 0
                announced = False
                try:
                    while (now := monotonic()) < deadline:
                        if now >= next_check:
                            next_check = now + 1
                            if not same_port():
                                obs.connection_error = "usb_identity_changed"
                                break
                        obs.feed(device.read(4096))
                        if obs.rows and not announced and (not obs.numbered or obs.live_sequences):
                            latest = obs.csi_rows[max(obs.live_sequences)] if obs.numbered else obs.rows[-1]
                            origin = monotonic() - latest["t_ms"] / 1000
                            if on_started:
                                on_started(origin)
                            if marks is not None:
                                marks.start(origin)
                                print("正在采样。先静置约 5 秒，观察者在动作开始时按 1、结束时按 2。", flush=True)
                            else:
                                print(f"{mode} · {label} · 正在采样，现在可执行动作。", flush=True)
                            announced = True
                        if marks is not None and announced and not obs.end:
                            marks.poll()
                        if (obs.firmware_changed or obs.display_errors or obs.uncompleted_tiles
                                or obs.receipt and obs.receipt["state"] == "rejected"
                                or obs.end and obs.receipt and obs.display_confirmed()
                                or obs.sent_at is not None and obs.receipt is None
                                and int(now * 1000) - obs.sent_at >= REQUEST_TIMEOUT_MS):
                            break
                        frame = obs.next_frame(int(monotonic() * 1000))
                        if frame and not obs.firmware_changed and device.write(frame) != len(frame):
                            raise OSError("partial USB write")
                        if obs.firmware_changed:
                            break
                finally:
                    frame = obs.close_frame() if not (obs.connection_error or obs.firmware_changed) else None
                    if frame:
                        sleep(session.REPLY_INTERVAL_MS / 1000 + 0.1)
                        if device.write(frame) != len(frame):
                            raise OSError("partial USB session close")
        except (ValueError, OSError) as error:
            obs.connection_error = str(error)
        except KeyboardInterrupt:
            obs.connection_error = "interrupted"

    device_id, boot_id, observed_app = obs.device or (None, None, None)
    report = {
        "schema": "deskbot.sensor_lab/v1", "status": obs.capture_status(), "mode": mode,
        "label": label, "port": port, "device_id": device_id, "boot_id": boot_id,
        "app_elf_sha256": observed_app, "expected_app_elf_sha256": app, "receipt": obs.receipt,
        "begin": obs.begin, "probe": obs.probe, "end": obs.end, "samples": obs.rows,
        "stages": obs.stages,
        "transfer": {
            "numbered": obs.numbered, "live_rows": len(obs.live_sequences),
            "replay_rows": len(obs.replay_sequences),
            "recovered_rows": len(obs.replay_sequences - obs.live_sequences),
            "missing_sequences": (sorted(set(range(1, obs.end["samples"] + 1)) - obs.csi_rows.keys())
                                  if obs.numbered and obs.end else []),
            "dropped_console_lines": obs.dropped_lines,
        },
        "summary": summarize(mode, obs.rows), "invalid_sensor_lines": obs.invalid_sensor_lines,
        "display": {
            "samples": obs.display_samples, "errors": obs.display_errors,
            "uncompleted_tiles": obs.uncompleted_tiles, "face_frames": obs.face_frames,
            "reply_audio": obs.reply_audio,
        },
        "connection_error": obs.connection_error, "notes": sorted(obs.notes),
    }
    if marks is not None:
        marks.annotate(report)
    write_json(run / "report.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-report", type=Path, required=True)
    parser.add_argument("--port", required=True)
    parser.add_argument("--label", required=True, help="label for the physical test condition")
    parser.add_argument("--no-prompt", action="store_true", help="capture a previously prepared condition")
    parser.add_argument("--mark-keys", action="store_true", help="CSI observer marks start (1) and end (2) in a Windows console")
    args = parser.parse_args()
    try:
        build = json.loads(args.build_report.read_bytes())
        mode, app = build["sensor_lab"], build["app_elf_sha256"]
        if (build["exit_code"] != 0 or mode not in contract.MODES
                or not re.fullmatch(r"[a-f0-9]{64}", app)):
            raise ValueError("a successful sensor experiment build report is required")
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.error(str(error))
    if not re.fullmatch(r"COM[1-9][0-9]{0,3}", args.port):
        parser.error("expected an ESP USB Serial/JTAG COM port")
    if args.label not in contract.CONDITIONS[mode]:
        parser.error(f"choose a {mode} condition label: {', '.join(contract.CONDITIONS[mode])}")
    marks = None
    if args.mark_keys:
        if mode != "csi" or args.label not in ("near_hand", "pass"):
            parser.error("--mark-keys requires CSI near_hand or pass")
        if sys.platform != "win32" or not sys.stdin.isatty():
            parser.error("--mark-keys requires an interactive Windows console")
        import msvcrt
        marks = ActionMarks(msvcrt)
    if not args.no_prompt:
        print(contract.CONDITIONS[mode][args.label])
        input("让桌宠回到主页待机。按回车后等到「正在采样」，再按提示操作。")
    run = new_run("sensor-observations", f"{mode}-{args.label}")
    report = capture(args.port, mode, app, args.label, run, marks=marks)
    print(f"{mode} · {report['status']} · {len(report['samples'])} samples · {run / 'report.json'}")
    return int(report["status"] != "completed")


if __name__ == "__main__":
    raise SystemExit(main())
