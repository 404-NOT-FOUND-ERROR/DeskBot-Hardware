"""Replay recorded DeskBot CSI captures with disjoint calibration and evaluation."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from math import ceil, dist, fsum, isfinite, sqrt
from pathlib import Path
from statistics import median

from protocol.studio_sensor_lab import CSI_NUMBERED_FIELDS, CSI_POWER_FIELDS, MAX_CSI_SAMPLES
from scripts.build_log import ROOT, write_json


MANIFEST = ROOT / "contracts/csi-replay.v1.json"
OUTPUT = ROOT / "artifacts/csi-replay"
SCORE_FIELDS = {
    "fixed": "score",
    "local": "score",
    "confirmed": "score",
    "median_local": "median_score",
    "median_confirmed": "median_score",
}
METHODS = tuple(SCORE_FIELDS)
CONFIRMED = {"confirmed", "median_confirmed"}
MOTION_LABELS = {"pass", "near_hand"}
CONTROL_LABELS = {"quiet", "seated"}
DEFAULT_CONFIG = {
    "bin_ms": 100, "window_ms": 1000, "minimum_coverage": 0.7,
    "maximum_pair_gap_ms": 250, "analysis_ms": [1000, 17000], "cue_ms": [6000, 11000],
    "enter_mad": 6, "exit_mad": 3, "mad_floor": 0.000001,
    "minimum_calibration_windows": 8, "enter_windows": 2, "exit_windows": 2, "hold_ms": 2000,
}


def read(path):
    return json.loads(path.read_bytes())


def source(path):
    raw = path.read_bytes()
    return {"path": path.resolve().relative_to(ROOT.resolve()).as_posix(), "sha256": sha256(raw).hexdigest()}


def percentile(values, fraction=0.9):
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def validate_config(config):
    if set(config) != set(DEFAULT_CONFIG):
        raise ValueError("unknown_replay_config")
    integer_keys = ("bin_ms", "window_ms", "maximum_pair_gap_ms", "minimum_calibration_windows",
                    "enter_windows", "exit_windows")
    if any(type(config[key]) is not int or config[key] <= 0 for key in integer_keys):
        raise ValueError("invalid_positive_integer_config")
    if type(config["hold_ms"]) is not int or config["hold_ms"] < 0:
        raise ValueError("invalid_hold_ms")
    for key in ("minimum_coverage", "enter_mad", "exit_mad", "mad_floor"):
        value = config[key]
        if type(value) not in (int, float) or not isfinite(value) or value <= 0:
            raise ValueError("invalid_numeric_config")
    if (config["window_ms"] % config["bin_ms"] or config["window_ms"] < 3 * config["bin_ms"]
            or config["minimum_coverage"] > 1 or config["exit_mad"] >= config["enter_mad"]):
        raise ValueError("invalid_window_or_threshold_config")
    for key in ("analysis_ms", "cue_ms"):
        bounds = config[key]
        if (not isinstance(bounds, list) or len(bounds) != 2
                or any(type(value) is not int or value < 0 or value % config["window_ms"] for value in bounds)
                or bounds[0] >= bounds[1]):
            raise ValueError("invalid_time_bounds")
    if not config["analysis_ms"][0] <= config["cue_ms"][0] < config["cue_ms"][1] <= config["analysis_ms"][1]:
        raise ValueError("cue_outside_analysis")


def validate_capture(report, expected):
    """Keep transport, device and display failures visible in the exclusion list."""
    if (report["schema"] != "deskbot.sensor_lab/v1" or report["mode"] != "csi"
            or report["status"] != "completed"):
        raise ValueError("capture_status_" + str(report.get("status")))
    if report["label"] not in MOTION_LABELS | CONTROL_LABELS:
        raise ValueError("unsupported_condition")
    if any(report[key] != expected[key] for key in ("device_id", "boot_id", "app_elf_sha256")):
        raise ValueError("device_boot_or_firmware_mismatch")
    if report["expected_app_elf_sha256"] != report["app_elf_sha256"]:
        raise ValueError("capture_firmware_mismatch")
    receipt = report["receipt"]
    if (receipt["target_id"] != report["device_id"] or receipt["boot_id"] != report["boot_id"]
            or receipt["state"] != "ready" or receipt["reason"] != "sensor_started"):
        raise ValueError("capture_receipt_mismatch")
    end, display, transfer = report["end"], report["display"], report["transfer"]
    if (end["reason"] != "completed" or end["errors"] or end["dropped"] or display["errors"]
            or display["uncompleted_tiles"] or report["invalid_sensor_lines"] or report["connection_error"]):
        raise ValueError("capture_or_display_errors")
    rows = report["samples"]
    if (not 1 <= len(rows) <= MAX_CSI_SAMPLES or end["samples"] != len(rows)
            or not transfer["numbered"] or transfer["missing_sequences"]):
        raise ValueError("incomplete_numbered_capture")
    if [row["seq"] for row in rows] != list(range(1, len(rows) + 1)):
        raise ValueError("invalid_sample_sequences")
    previous = -1
    for row in rows:
        if set(row) != set(CSI_NUMBERED_FIELDS) or any(type(value) is not int for value in row.values()):
            raise ValueError("invalid_sample_fields")
        if (not previous < row["t_ms"] < report["begin"]["duration_ms"]
                or not 0 <= row["format"] <= 3 or not -128 <= row["rssi"] <= 0
                or not 0 <= row["agc"] <= 255 or not -128 <= row["fft"] <= 127
                or row["first_word_invalid"] not in (0, 1)
                or any(not 0 <= row[key] <= 32768 for key in CSI_POWER_FIELDS)):
            raise ValueError("invalid_sample_values_or_time")
        previous = row["t_ms"]
    channels = [item["channel"] for item in report["probe"]]
    if len(channels) != 1 or type(channels[0]) is not int or not 1 <= channels[0] <= 14:
        raise ValueError("invalid_radio_channel")


def time_windows(rows, config):
    """Use one frame per time bin. Missing bins remain empty."""
    bins = {}
    width = config["bin_ms"]
    for row in rows:
        amplitudes = [sqrt(row[key]) for key in CSI_POWER_FIELDS]
        total = fsum(amplitudes)
        if not total:
            continue
        number = (row["t_ms"] + width // 2) // width
        center_distance = abs(row["t_ms"] - number * width)
        prior = bins.get(number)
        if prior is None or center_distance < prior[0]:
            bins[number] = (center_distance, row, [value / total for value in amplitudes])
    count = config["window_ms"] // width
    result = []
    for start in range(*config["analysis_ms"], config["window_ms"]):
        selected = [bins.get(number) for number in range(start // width, start // width + count)]
        changes, same_gain, gain_changes = [], [], 0
        for before, after in zip(selected, selected[1:]):
            if before is None or after is None:
                continue
            left, right = before[1], after[1]
            if (right["t_ms"] - left["t_ms"] > config["maximum_pair_gap_ms"]
                    or left["format"] != right["format"]):
                continue
            value = dist(before[2], after[2])
            changes.append(value)
            if (left["agc"], left["fft"]) == (right["agc"], right["fft"]):
                same_gain.append(value)
            else:
                gain_changes += 1
        occupied = sum(value is not None for value in selected)
        ready = (occupied >= ceil(count * config["minimum_coverage"])
                 and len(changes) >= ceil((count - 1) * config["minimum_coverage"]))
        result.append({
            "start_ms": start, "end_ms": start + config["window_ms"], "ready": ready,
            "occupied_bins": occupied, "expected_bins": count, "adjacent_pairs": len(changes),
            "coverage": occupied / count, "pair_coverage": len(changes) / (count - 1),
            "score": percentile(changes) if ready else None, "gain_transitions": gain_changes,
            "median_score": median(changes) if ready else None,
            "same_gain_pairs": len(same_gain), "same_gain_score": percentile(same_gain),
        })
    return result


def fit_local(record, config, *, score_field="score"):
    if score_field not in ("score", "median_score"):
        raise ValueError("unsupported_score_field")
    if record["condition"] != "quiet" or record["role"] != "calibration":
        raise ValueError("local_calibration_requires_reserved_quiet_capture")
    values = [window[score_field] for window in record["windows"] if window["ready"]]
    if len(values) < config["minimum_calibration_windows"]:
        raise ValueError("insufficient_calibration_coverage")
    center = median(values)
    mad = max(median(abs(value - center) for value in values), config["mad_floor"])
    return {"enter": center + config["enter_mad"] * mad,
            "exit": center + config["exit_mad"] * mad, "median": center, "mad": mad,
            "ready_windows": len(values), "source": record["source"], "score_field": score_field}


def fit_fixed(records, config):
    groups = {label: [] for label in ("quiet", "pass")}
    for record in records:
        timing = record.get("timing", {})
        start, end = timing["interval_ms"] if timing.get("basis") == "operator_keys" else config["cue_ms"]
        values = [window["score"] for window in record["windows"] if window["ready"]
                  and window["end_ms"] > start and window["start_ms"] < end]
        if record["condition"] in groups and values:
            groups[record["condition"]].append(percentile(values))
    if not all(groups.values()):
        raise ValueError("fixed_reference_requires_quiet_and_pass")
    quiet_upper, pass_lower = max(groups["quiet"]), min(groups["pass"])
    return {"enter": (quiet_upper + pass_lower) / 2, "exit": (quiet_upper + pass_lower) / 2,
            "quiet_upper": quiet_upper, "pass_lower": pass_lower, "separated": quiet_upper < pass_lower,
            "training_sources": [record["source"] for record in records], "selection": "exploratory_midpoint"}


def replay(windows, threshold, config, *, confirmed, score_field="score"):
    state, high, low, hold_until = "idle", 0, 0, 0
    output = []
    previous_end = None
    for window in windows:
        if previous_end is not None and window["start_ms"] != previous_end:
            state, high, low, hold_until = "idle", 0, 0, 0
        previous_end = window["end_ms"]
        if not window["ready"]:
            state, high, low, hold_until = "unknown", 0, 0, 0
        elif not confirmed:
            state = "motion" if window[score_field] > threshold["enter"] else "idle"
        else:
            if state == "unknown":
                state = "idle"
            high = high + 1 if window[score_field] > threshold["enter"] else 0
            low = low + 1 if window[score_field] < threshold["exit"] else 0
            if high >= config["enter_windows"]:
                state = "motion"
            if state == "motion":
                if window[score_field] > threshold["enter"]:
                    hold_until = window["end_ms"] + config["hold_ms"]
                if low >= config["exit_windows"] and window["end_ms"] >= hold_until:
                    state = "idle"
        output.append(state)
    return output


def scoring_interval(report, config):
    """Keep a cue distinct from an operator mark. Never impute a missing key press."""
    marks = report.get("action_marks")
    if report["label"] in CONTROL_LABELS:
        if "action_marks" in report:
            raise ValueError("unexpected_control_marks")
        return {"basis": "control", "interval_ms": config["analysis_ms"]}
    if "action_marks" not in report:
        return {"basis": "cue", "interval_ms": config["cue_ms"]}
    if (not isinstance(marks, dict) or marks.get("basis") != "operator_keys"
            or marks.get("anchor") != "first_live_usb_read"):
        raise ValueError("unknown_action_marks")
    live = report.get("transfer", {}).get("live_rows")
    if type(live) is not int or not 1 <= live <= len(report["samples"]):
        raise ValueError("action_marks_require_live_samples")
    bounds = marks.get("interval_ms")
    start, stop = config["analysis_ms"]
    if (not isinstance(bounds, list) or len(bounds) != 2 or any(type(n) is not int for n in bounds)
            or not start <= bounds[0] < bounds[1] <= stop or stop > report["begin"]["duration_ms"]):
        raise ValueError("invalid_action_marks")
    return marks


def evaluate(record, states, config, *, score_field="score", threshold=None):
    positive = record["condition"] in MOTION_LABELS
    timing = record.get("timing") or scoring_interval({"label": record["condition"]}, config)
    start, end = timing["interval_ms"]
    # A partly overlapping window belongs to the action. Never count a carried
    # hold as a fresh alert, even if it spans the cue or an operator mark.
    segments = {key: {"entries": 0, "ready": 0, "windows": 0}
                for key in (("before", "target", "after") if positive else ("target",))}
    alerts, ratios = [], []
    previous = None
    for window, state in zip(record["windows"], states, strict=True):
        key = "target"
        if positive:
            if window["end_ms"] <= start:
                key = "before"
            elif window["start_ms"] >= end:
                key = "after"
        part = segments[key]
        part["windows"] += 1
        part["ready"] += int(state != "unknown")
        if state == "motion" and previous != "motion":
            part["entries"] += 1
            if key == "target":
                alerts.append(window["end_ms"] - start)
        if key == "target" and state != "unknown" and threshold and threshold["enter"] > 0:
            ratios.append(window[score_field] / threshold["enter"])
        previous = state
    ready, total = segments["target"]["ready"], segments["target"]["windows"]
    if not total or ready < ceil(total * config["minimum_coverage"]):
        outcome = "unscorable"
    elif positive:
        outcome = "hit" if alerts else "miss"
    else:
        outcome = "false_alert" if alerts else "clear"
    flanks = [segments[key] for key in ("before", "after")] if positive else []
    context = None
    if positive:
        if any(not part["windows"] or part["ready"] < ceil(part["windows"] * config["minimum_coverage"])
               for part in flanks):
            context = "incomplete_context"
        elif any(part["entries"] for part in flanks):
            context = "other_entries"
        else:
            context = "no_other_entries"
    delay = alerts[0] if outcome == "hit" else None
    return {"outcome": outcome, "ready_windows": ready, "scored_windows": total, "segments": segments,
            "context": context,
            "peak_to_threshold": max(ratios, default=None),
            "first_alert_after_cue_ms": delay if timing["basis"] == "cue" else None,
            "first_alert_after_mark_ms": delay if timing["basis"] == "operator_keys" else None}


def classify(record, method, threshold, config):
    field = SCORE_FIELDS[method]
    states = replay(record["windows"], threshold, config, confirmed=method in CONFIRMED, score_field=field)
    return dict(evaluate(record, states, config, score_field=field, threshold=threshold), states=states)


def empty_counts():
    return dict(hit=0, miss=0, false_alert=0, clear=0, unscorable=0, excluded_from_evaluation=0)


def calibration_checks(records, config):
    """Rotate the quiet recording, never using its own alerts in the counts."""
    checks = []
    for index, quiet in enumerate(records):
        if quiet["condition"] != "quiet":
            continue
        row = {"capture_index": index, "primary": quiet["role"] == "calibration", "methods": {}}
        checks.append(row)
        if sum(w["ready"] for w in quiet["windows"]) < config["minimum_calibration_windows"]:
            row["excluded"] = "insufficient_calibration_coverage"
            continue
        for method in METHODS:
            if method == "fixed":
                continue
            threshold = fit_local(dict(quiet, role="calibration"), config, score_field=SCORE_FIELDS[method])
            counts = empty_counts()
            counts["excluded_from_evaluation"] = 1
            for other in records:
                if other is not quiet:
                    outcome = classify(other, method, threshold, config)["outcome"]
                    counts[outcome] += 1
            row["methods"][method] = {"enter": threshold["enter"], "counts": counts}
    return checks


def load_session(spec, config):
    index_path, guide_path = ROOT / spec["index"], ROOT / spec["guide"]
    index, guide = read(index_path), read(guide_path)
    entries = {item["report"]: item for item in index.get("records", [])}
    attempts = {item["report"]: item for item in guide["attempts"]}
    entries.update(attempts)
    records, excluded = [], []
    expected = {"device_id": spec["device_id"], "boot_id": guide["boot_id"],
                "app_elf_sha256": guide["app_elf_sha256"]}
    for name, entry in entries.items():
        attempt = attempts.get(name)
        if attempt is not None and not attempt["confirmed"]:
            excluded.append({"path": name, "reasons": ["action_unconfirmed", "capture_status_" + attempt["status"]]})
            continue
        path = ROOT / name
        try:
            report = read(path)
            validate_capture(report, expected)
            label = entry.get("condition", entry.get("label"))
            if report["label"] != label:
                raise ValueError("label_differs_from_index")
            if label in MOTION_LABELS and not attempt:
                raise ValueError("action_unconfirmed")
            activity = label
            if label == "pass":
                activity = entry.get("pass_kind", spec.get("pass_kind", "pass"))
                if activity not in ("desk_pass", "crossing", "pass"):
                    raise ValueError("unknown_pass_kind")
            timing = scoring_interval(report, config)
            if (timing["basis"] == "cue" and "cue_s" in guide
                    and [seconds * 1000 for seconds in guide["cue_s"]] != config["cue_ms"]):
                raise ValueError("guide_cue_mismatch")
            windows = time_windows(report["samples"], config)
        except (OSError, KeyError, TypeError, ValueError) as error:
            excluded.append({"path": name, "reasons": [str(error)]})
            continue
        records.append({
            "source": source(path), "condition": label,
            "activity": activity,
            "timing": timing, "median_rssi_dbm": median(row["rssi"] for row in report["samples"]),
            "role": "calibration" if name == spec["calibration"] else "evaluation",
            "annotation": "owner_confirmed" if attempt else "capture_script_only",
            "frames": len(report["samples"]), "channel": report["probe"][0]["channel"],
            "effective_hz": report["summary"]["effective_hz"],
            "device_id": report["device_id"], "boot_id": report["boot_id"],
            "app_elf_sha256": report["app_elf_sha256"], "windows": windows,
        })
    return {"id": spec["id"], "name": spec["name"], "context": spec["context"],
            "guide_phase": guide["phase"], "inputs": [source(index_path), source(guide_path)],
            "records": records, "excluded": excluded}


def build_report(manifest_path=MANIFEST):
    manifest = read(manifest_path)
    if manifest["schema"] != "deskbot.csi_replay_inputs/v1":
        raise ValueError("unsupported_manifest")
    config = {**DEFAULT_CONFIG, **manifest.get("config", {})}
    validate_config(config)
    sessions = [load_session(spec, config) for spec in manifest["sessions"]]
    paths = [record["source"]["path"] for item in sessions for record in item["records"]]
    if len(paths) != len(set(paths)):
        raise ValueError("capture_reused_across_sessions")
    reference = next(item for item in sessions if item["id"] == manifest["reference_session"])
    fixed = fit_fixed(reference["records"], config)
    for item in sessions:
        calibration = [record for record in item["records"] if record["role"] == "calibration"]
        if len(calibration) != 1:
            raise ValueError("each_session_requires_one_reserved_calibration_capture_" + item["id"])
        if len({record["channel"] for record in item["records"]}) != 1:
            raise ValueError("radio_channel_changed_" + item["id"])
        local = fit_local(calibration[0], config)
        median_local = fit_local(calibration[0], config, score_field="median_score")
        item["thresholds"] = {"fixed": fixed, "local": local, "confirmed": local,
                              "median_local": median_local, "median_confirmed": median_local}
        counts = {method: empty_counts() for method in METHODS}
        by_activity = {method: {} for method in METHODS}
        for record in item["records"]:
            record["methods"] = {}
            for method in METHODS:
                result = classify(record, method, item["thresholds"][method], config)
                eligible = (item["id"] != reference["id"] if method == "fixed"
                            else record["role"] == "evaluation")
                result["included_in_evaluation"] = eligible
                key = result["outcome"] if eligible else "excluded_from_evaluation"
                counts[method][key] += 1
                group = by_activity[method].setdefault(record["activity"], empty_counts())
                group[key] += 1
                record["methods"][method] = result
        item["counts"] = counts
        item["by_activity"] = by_activity
        item["calibration_checks"] = calibration_checks(item["records"], config)
    return {
        "schema": "deskbot.csi_replay/v1", "status": "offline_evaluated", "manifest": source(manifest_path),
        "config": config, "metric": "p90_of_adjacent_normalized_amplitude_shape_distance",
        "method_config": {key: {"score_field": field, "confirmed": key in CONFIRMED}
                          for key, field in SCORE_FIELDS.items()},
        "metrics": {
            "score": "p90_of_adjacent_normalized_amplitude_shape_distance",
            "median_score": "median_of_adjacent_normalized_amplitude_shape_distance",
        },
        "references": manifest["references"], "sessions": sessions,
        "summary": {"captures": len(paths), "frames": sum(record["frames"] for item in sessions for record in item["records"]),
                    "excluded": sum(len(item["excluded"]) for item in sessions)},
        "scope": {"hardware_accessed": False, "firmware_written": False,
                  "annotation": "see_record_timing_and_annotation", "long_idle_minutes": 0,
                  "operator_marked_actions": sum(record["timing"]["basis"] == "operator_keys"
                                                for item in sessions for record in item["records"]),
                  "candidate_selection": "retrospective", "independent_new_captures": 0,
                  "calibration_checks": "sensitivity_only_not_additional_trials",
                  "carrier_layout": "8_selected_LLTF_power_bins", "nominal_hz": 10,
                  "receiver_gain_compensation": False, "public_dataset_replayed": False},
    }


def write_report(report, output):
    output = output.resolve()
    protected = [ROOT / report["manifest"]["path"]]
    protected.extend(ROOT / record["source"]["path"] for item in report["sessions"] for record in item["records"])
    if any(output == path.resolve().parent or output in path.resolve().parents for path in protected):
        raise ValueError("output_directory_contains_replay_inputs")
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "report.json", report)
    template = (ROOT / "scripts/csi-replay.html").read_text(encoding="utf-8")
    payload = json.dumps(report, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    stylesheet = (ROOT / "scripts/deskbot-workbench-system.css").read_text(encoding="utf-8")
    page = template.replace("/* SHARED_STYLE */", stylesheet).replace("/* REPLAY_DATA */", payload)
    (output / "index.html").write_text(page, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    try:
        report = build_report(args.manifest)
        write_report(report, args.output)
    except (OSError, ValueError, KeyError, TypeError, StopIteration) as error:
        parser.error(str(error))
    print(json.dumps({**report["summary"], "page": str(args.output / "index.html"),
                      "counts": {item["id"]: item["counts"] for item in report["sessions"]}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
