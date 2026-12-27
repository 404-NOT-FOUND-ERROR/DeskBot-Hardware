"""Summarize LCD, frame timing, heap and audio from one verified device run."""

import hashlib
import json
from math import ceil
from pathlib import Path

from scripts.build_log import ROOT, write_json
from scripts.display_menu_observation import BASE_STEPS, HEAP_FIELDS, LATENCY_STEPS, LVGL_PHASES, TOOL_STEPS, focus_steps


INSTALL_SCHEMA = "deskbot.display_menu_install_check/v1"
OBSERVATION_SCHEMA = "deskbot.display_menu_observation/v1"
REPEAT_SCHEMA = "deskbot.display_menu_performance_repeat/v1"
SUITES = {"basic": BASE_STEPS, "tools": TOOL_STEPS, "latency": LATENCY_STEPS}
IDENTITY = ("port", "device_id", "boot_id", "app_elf_sha256")
OBSERVED = ("observed", "already_idle")
PAGE_TIMINGS = ("ready_delay_us", "first_delay_us", "frame_delay_us", *LVGL_PHASES)
PRESENTATION_FIELDS = (*PAGE_TIMINGS, "pixels", "blocks")
AUDIO_METRICS = ("first_write_ms", "max_receive_gap_ms", "max_write_gap_ms",
                 "decode_errors", "missing_frames", "concealed_frames", "rejected",
                 "empty_pcm_with_input", "empty_pcm_without_input", "written")


def source_path(path: Path) -> str:
    return (path.relative_to(ROOT) if path.is_relative_to(ROOT) else path).as_posix()


def read_report(path: Path, schema: str) -> dict:
    report = json.loads(path.read_bytes())
    if not isinstance(report, dict) or report.get("schema") != schema:
        raise ValueError(f"{path}: expected {schema}")
    return report


def memory_floor(points):
    return {field: min(point[field] for point in points if field in point)
            for field in HEAP_FIELDS if any(field in point for point in points)}


def summarize_performance(display_report: Path, observations=(), *, focus=None) -> tuple[dict, set[Path]]:
    display_report = display_report.resolve()
    regression = read_report(display_report, INSTALL_SCHEMA)
    suite = regression.get("suite")
    expected = SUITES.get(suite, ())
    if focus:
        if suite != "focus" or (regression.get("focus"), regression.get("target_state")) != focus or observations:
            raise ValueError("expected a dedicated focus report")
        expected = focus_steps(*focus)
    steps = regression.get("steps", [])
    identity = {field: regression.get(field) for field in IDENTITY}
    if (regression.get("result") != "passed" or not regression.get("plan_id")
            or not all(identity.values()) or not expected
            or not isinstance(steps, list) or any(not isinstance(step, dict) for step in steps)
            or [step.get("step") for step in steps] != [name for name, _, _ in expected]):
        raise ValueError(f"{display_report}: expected a complete passing display regression with device identity")

    inputs = {display_report}
    captures = []
    for step in steps:
        name = step["step"]
        if step.get("report") != f"{name}/report.json":
            raise ValueError(f"{name}: unexpected observation path")
        captures.append((name, (display_report.parent / step["report"]).resolve(), step))
    captures.extend((None, Path(path).resolve(), None) for path in observations)

    rows = []
    all_memory = []
    distributions = {}
    long_frames = []
    replies = []
    for name, path, step in captures:
        if path in inputs:
            raise ValueError(f"{path}: duplicate observation")
        inputs.add(path)
        report = read_report(path, OBSERVATION_SCHEMA)
        if any(report.get(field) != value for field, value in identity.items()):
            raise ValueError(f"{path}: observation is from another firmware, device, port or boot")
        samples = report.get("samples", [])
        if report.get("result") not in OBSERVED or not samples:
            raise ValueError(f"{path}: observation did not complete")
        if step and (step.get("boot_id") != identity["boot_id"]
                     or step.get("result") != report["result"]
                     or step.get("samples") != len(samples)
                     or any(step.get(field) != report.get(field) for field in
                            ("display_errors", "uncompleted_tiles"))):
            raise ValueError(f"{path}: observation disagrees with the regression step")

        source = {"step": name, "report": source_path(path)}
        touch = report.get("touch") or {}
        presentation = touch.get("presentation") or {}
        if focus:
            _, action, state = expected[len(rows)]
            cleanup = action == "home-tap" and state == "listening"
            if (report.get("connection_error") or report["display_errors"] or report["uncompleted_tiles"]
                    or not (cleanup and report["result"] == "already_idle" or
                            report["result"] == "observed" and touch.get("action") == action
                            and touch.get("initial_application") == state)):
                raise ValueError(f"{name}: focus action or state differs from the requested route")
            if cleanup:
                last = samples[-1]
                if (last.get("page", {}).get("value") != "home"
                        or last.get("application", {}).get("value") != "idle"
                        or last["application"].get("phase") != "settled"):
                    raise ValueError("focus did not return to idle")
        points = [sample["memory"] for sample in samples if sample.get("memory")]
        points.extend(report.get("heap_phases", []))
        all_memory.extend(points)
        row = dict(source, action=touch.get("action"), application=touch.get("initial_application"),
                   visit=(step or {}).get("visit"), samples=len(samples), memory_floor=memory_floor(points),
                   display_errors=report["display_errors"], uncompleted_tiles=report["uncompleted_tiles"])
        if not step:
            row["speaking_samples"] = [dict(memory=sample["memory"], at_ms=sample.get("at_ms"))
                                       for sample in samples if sample.get("memory") and
                                       (sample.get("application") or {}).get("value") == "speaking"]
        if presentation.get("state") == "completed":
            row["presentation"] = {field: presentation[field] for field in PRESENTATION_FIELDS
                                   if field in presentation}
            row["presentation"]["origin"] = presentation["origin"]
        for field in ("first_open_memory", "widget_creation_memory"):
            if step and field in step:
                row[field] = step[field]
        rows.append(row)

        for window in report.get("face_pipeline", []):
            for field, metric in window["metrics"].items():
                if metric["count"]:
                    distributions.setdefault((window["mode"], field), []).append(dict(metric, source=source["report"]))
        long_frames.extend(dict(source, **sample) for sample in report.get("face_frames", [])
                           if sample["cadence_us"] >= 80_000)
        replies.extend(dict(source, **reply) for reply in report.get("reply_audio", []))

    modes = {}
    for (mode, field), windows in sorted(distributions.items()):
        # These are summaries of separate firmware windows, not pooled percentiles.
        modes.setdefault(mode, {})[field] = {
            "windows": len(windows),
            "samples": sum(metric["count"] for metric in windows),
            "max_window_p95_us": max(metric["p95_us"] for metric in windows),
            "max_us": max(metric["max_us"] for metric in windows),
            "source": max(windows, key=lambda m: m["p95_us"])["source"],
        }
    return {
        "schema": "deskbot.display_menu_performance/v1",
        **identity,
        "plan_id": regression["plan_id"],
        "suite": suite,
        "install_boot_id": regression.get("install_boot_id"),
        "display_regression": source_path(display_report),
        "memory_floor": memory_floor(all_memory),
        "display_errors": sum(row["display_errors"] for row in rows),
        "uncompleted_tiles": sum(row["uncompleted_tiles"] for row in rows),
        "observations": rows,
        "face_modes": modes,
        "logged_long_frames": sorted(long_frames, key=lambda row: (-row["cadence_us"], row["frame_id"])),
        "reply_audio": sorted(replies, key=lambda row: row["log_ms"]),
    }, inputs


def save_report(output: Path, inputs: set[Path], report: dict) -> Path:
    output = output.resolve()
    if output in inputs or output.with_suffix(".tmp").resolve() in inputs:
        raise ValueError(f"{output}: output would overwrite an input report")
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, report)
    return output


def write_performance_summary(display_report: Path, observations, output: Path | None) -> Path:
    summary, inputs = summarize_performance(display_report, observations)
    output = save_report(output or display_report.with_name("performance-summary.json"), inputs, summary)
    print(f"{summary['suite']} · {len(summary['observations'])} observations"
          f" · {len(summary['logged_long_frames'])} logged long frames"
          f" · {len(summary['reply_audio'])} replies · {output}")
    return output


def repeat_performance(display_reports, observations=()) -> tuple[dict, set[Path]]:
    """Aggregate repeated page timings from one device and one App ELF."""
    paths = [Path(path).resolve() for path in display_reports]
    observation_paths = [Path(path).resolve() for path in observations]
    if not paths:
        raise ValueError("repeat needs a complete display regression report")
    if len(paths) + len(observation_paths) < 2:
        raise ValueError("repeat needs at least two measurements")
    if len(set(paths)) != len(paths):
        raise ValueError("repeat reports must be unique")
    if set(paths) & set(observation_paths):
        raise ValueError("a display regression report cannot also be an observation")

    summaries = []
    inputs = set()
    identity = None
    for path in paths:
        summary, sources = summarize_performance(path)
        current = {field: summary[field] for field in ("port", "device_id", "app_elf_sha256")}
        if identity is None:
            identity = current
        elif current != identity:
            raise ValueError("repeat requires the same device, port and App ELF")
        summaries.append(summary)
        inputs.update(sources)

    grouped = {}
    seen = {}
    duplicates = []
    for summary in summaries:
        for row in summary["observations"]:
            presentation = row.get("presentation")
            if not presentation:
                continue
            context = page_context(row)
            observation_path = Path(row["report"])
            if not observation_path.is_absolute():
                observation_path = ROOT / observation_path
            digest = hashlib.sha256(observation_path.read_bytes()).hexdigest()
            duplicate_key = (context, digest)
            source = {"report": summary["display_regression"], "observation": row["report"]}
            if duplicate_key in seen:
                duplicates.append({**source, "sha256": digest, "duplicate_of": seen[duplicate_key]})
                continue
            seen[duplicate_key] = source
            sample = {
                **source,
                "kind": "regression_observation",
                "suite": summary["suite"],
                "boot_id": summary["boot_id"],
                "sha256": digest,
                "timings_us": {field: presentation[field] for field in PAGE_TIMINGS if field in presentation},
            }
            grouped.setdefault(context, []).append(sample)

    direct_observations = []
    for path in observation_paths:
        report = read_report(path, OBSERVATION_SCHEMA)
        if (not report.get("boot_id") or any(report.get(field) != value for field, value in identity.items())):
            raise ValueError(f"{path}: observation is from another device, port or App ELF")
        if (report.get("result") not in OBSERVED or report.get("connection_error")
                or report.get("display_errors") != 0 or report.get("uncompleted_tiles") != 0):
            raise ValueError(f"{path}: repeat observation did not complete cleanly")
        touch = report.get("touch") or {}
        presentation = touch.get("presentation") or {}
        if (presentation.get("state") != "completed" or not touch.get("action")
                or not touch.get("initial_application")
                or any(type(presentation.get(field)) is not int for field in ("first_delay_us", "frame_delay_us"))):
            raise ValueError(f"{path}: repeat observation needs a completed page action and both timings")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        context = (touch["action"], touch["initial_application"], None, presentation.get("origin"))
        source_path_name = source_path(path)
        source = {"report": source_path_name, "observation": source_path_name}
        duplicate_key = (context, digest)
        if duplicate_key in seen:
            duplicates.append({**source, "sha256": digest, "duplicate_of": seen[duplicate_key]})
            direct_observations.append(source_path_name)
            inputs.add(path)
            continue
        seen[duplicate_key] = source
        grouped.setdefault(context, []).append({
            **source,
            "kind": "standalone_observation",
            "suite": None,
            "boot_id": report["boot_id"],
            "sha256": digest,
            "timings_us": {field: presentation[field] for field in PAGE_TIMINGS if field in presentation},
        })
        direct_observations.append(source_path_name)
        inputs.add(path)

    groups = []
    for (action, application, visit, origin), samples in sorted(grouped.items(), key=lambda item: tuple(str(v) for v in item[0])):
        timings = {}
        for field in PAGE_TIMINGS:
            values = [sample["timings_us"][field] for sample in samples
                      if type(sample["timings_us"].get(field)) is int]
            if values:
                timings[field] = distribution(values)
        groups.append({
            "action": action,
            "application": application,
            "visit": visit,
            "origin": origin,
            "samples": len(samples),
            "timings_us": timings,
            "records": samples,
        })

    return {
        "schema": REPEAT_SCHEMA,
        **identity,
        "reports": [{
            "report": summary["display_regression"],
            "suite": summary["suite"],
            "boot_id": summary["boot_id"],
        } for summary in summaries],
        "direct_observations": direct_observations,
        "boot_ids": sorted({summary["boot_id"] for summary in summaries} |
                            {read_report(path, OBSERVATION_SCHEMA)["boot_id"] for path in observation_paths}),
        "unique_samples": sum(group["samples"] for group in groups),
        "duplicate_samples": len(duplicates),
        "duplicates": duplicates,
        "groups": groups,
    }, inputs


def write_performance_repeat(display_reports, output: Path | None, observations=()) -> Path:
    report, inputs = repeat_performance(display_reports, observations)
    output = save_report(output or Path(display_reports[-1]).resolve().with_name("performance-repeat.json"), inputs, report)
    print(f"{len(report['reports'])} regressions · {len(report['groups'])} contexts · "
          f"{report['unique_samples']} unique samples · {report['duplicate_samples']} duplicates · {output}")
    return output


def compare_value(baseline, candidate) -> dict:
    return {
        "baseline": baseline,
        "candidate": candidate,
        "delta": candidate - baseline if baseline is not None and candidate is not None else None,
    }


def compare_values(baseline: dict, candidate: dict) -> dict:
    return {field: compare_value(baseline.get(field), candidate.get(field))
            for field in sorted(baseline.keys() | candidate.keys())}


def distribution(values: list[int]) -> dict | None:
    if not values:
        return None
    ordered = sorted(values)
    return {"samples": len(ordered), "p50": ordered[ceil(len(ordered) * .50) - 1],
            "p95": ordered[ceil(len(ordered) * .95) - 1], "max": ordered[-1]}


def compare_statistics(baseline: dict | None, candidate: dict | None, statistic: str) -> dict:
    change = compare_value((baseline or {}).get(statistic), (candidate or {}).get(statistic))
    return {"baseline": baseline, "candidate": candidate, f"{statistic}_delta": change["delta"]}


def compare_distributions(baseline: list[dict], candidate: list[dict], fields: tuple[str, ...]) -> dict:
    result = {}
    for field in fields:
        before = distribution([row[field] for row in baseline if field in row])
        after = distribution([row[field] for row in candidate if field in row])
        if before or after:
            result[field] = compare_statistics(before, after, "p95")
    return result


def page_context(row):
    visit = row["visit"]
    if visit is None and {"before", "after"} <= row.get("first_open_memory", {}).keys():
        visit = "created"
    return row["action"], row["application"], visit, row.get("presentation", {}).get("origin")


def page_presentations(summary: dict) -> dict:
    groups = {}
    for row in summary["observations"]:
        if row["step"] is None or not row.get("presentation"):
            continue
        groups.setdefault(page_context(row), []).append(row)
    return groups


def comparison_source(summary: dict) -> dict:
    fields = ("port", "boot_id", "app_elf_sha256", "plan_id", "display_regression")
    return {field: summary[field] for field in fields} | {
        "extra_observations": [row["report"] for row in summary["observations"] if row["step"] is None],
    }


def compare_performance(baseline_report: Path, candidate_report: Path, *,
                        baseline_observations=(), candidate_observations=(), budget=False,
                        focused=()) -> tuple[dict, set[Path]]:
    baseline, baseline_inputs = summarize_performance(baseline_report, baseline_observations)
    candidate, candidate_inputs = summarize_performance(candidate_report, candidate_observations)
    if (baseline["device_id"] != candidate["device_id"]
            or baseline["port"] != candidate["port"]
            or baseline["suite"] != candidate["suite"]):
        raise ValueError("performance comparison requires the same device, port and display suite")
    if baseline["boot_id"] == candidate["boot_id"]:
        raise ValueError("performance comparison requires independent firmware boots")
    if baseline_inputs & candidate_inputs:
        raise ValueError("performance comparison requires independent observation reports")

    before_pages = page_presentations(baseline)
    after_pages = page_presentations(candidate)
    pages = []
    for key in dict.fromkeys((*before_pages, *after_pages)):
        action, application, visit, origin = key
        before, after = before_pages.get(key, []), after_pages.get(key, [])
        pages.append({
            "action": action, "application": application, "visit": visit, "origin": origin,
            "baseline_reports": [row["report"] for row in before],
            "candidate_reports": [row["report"] for row in after],
            "timings_us": compare_distributions([row["presentation"] for row in before],
                                                [row["presentation"] for row in after], PAGE_TIMINGS),
        })

    before_modes, after_modes = baseline["face_modes"], candidate["face_modes"]
    modes = {}
    for mode in sorted(before_modes.keys() | after_modes.keys()):
        before, after = before_modes.get(mode, {}), after_modes.get(mode, {})
        modes[mode] = {
            field: compare_statistics(before.get(field), after.get(field), "max_window_p95_us")
            for field in sorted(before.keys() | after.keys())
        }

    before_audio, after_audio = baseline["reply_audio"], candidate["reply_audio"]
    result = {
        "schema": "deskbot.display_menu_performance_comparison/v1",
        "device_id": baseline["device_id"], "suite": baseline["suite"],
        "baseline": comparison_source(baseline), "candidate": comparison_source(candidate),
        "page_presentations": pages,
        "memory_floor": compare_values(baseline["memory_floor"], candidate["memory_floor"]),
        "display": {field: compare_value(baseline[field], candidate[field])
                    for field in ("display_errors", "uncompleted_tiles")},
        "face_modes": modes,
        "reply_audio": {
            "samples": {"baseline": len(before_audio), "candidate": len(after_audio)},
            "metrics": compare_distributions(before_audio, after_audio, AUDIO_METRICS),
        },
    }
    inputs = baseline_inputs | candidate_inputs
    if budget:
        from scripts.performance_budget import LIMITS, evaluate
        inputs.add(LIMITS.resolve())
        result["budget"] = evaluate(result, baseline, candidate, focused=focused)
        from scripts.performance_retest import build_plan
        result["retest"] = build_plan(result)
    return result, inputs


def write_performance_comparison(baseline_report: Path, candidate_report: Path, output: Path | None, *,
                                 baseline_observations=(), candidate_observations=(), budget=False,
                                 require_budget=False) -> Path:
    report, inputs = compare_performance(baseline_report, candidate_report,
                                         baseline_observations=baseline_observations,
                                         candidate_observations=candidate_observations,
                                         budget=budget or require_budget)
    output = save_report(output or candidate_report.with_name("performance-comparison.json"), inputs, report)
    print(f"{report['suite']} · {len(report['page_presentations'])} page timing groups · {output}")
    if "budget" in report:
        decision = report["budget"]
        print(f"{decision['id']} · {decision['status']} · {decision['counts']}")
        first = decision["first_issue"]
        if first:
            print(f"{first['label']} · {first['reason']} · {first['source']}")
        if require_budget and decision["status"] != "passed":
            raise ValueError("performance budget needs attention, see the saved comparison")
    return output
