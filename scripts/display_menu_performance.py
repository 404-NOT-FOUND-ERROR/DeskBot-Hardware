"""Summarize LCD, frame timing, heap and audio from one verified device run."""

"""Summarize LCD, frame timing, heap and audio from one verified device run."""

import json
from pathlib import Path

from scripts.build_log import ROOT, write_json
from scripts.display_menu_observation import BASE_STEPS, HEAP_FIELDS, LATENCY_STEPS, TOOL_STEPS


INSTALL_SCHEMA = "deskbot.display_menu_install_check/v1"
OBSERVATION_SCHEMA = "deskbot.display_menu_observation/v1"
SUITES = {"basic": BASE_STEPS, "tools": TOOL_STEPS, "latency": LATENCY_STEPS}
IDENTITY = ("port", "device_id", "boot_id", "app_elf_sha256")
OBSERVED = ("observed", "already_idle")
PRESENTATION_FIELDS = (
    "ready_delay_us", "first_delay_us", "frame_delay_us", "pixels", "blocks",
    "render_queue_us", "first_draw_us", "swap_total_us", "lcd_total_us",
)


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


def summarize_performance(display_report: Path, observations=()) -> tuple[dict, set[Path]]:
    display_report = display_report.resolve()
    regression = read_report(display_report, INSTALL_SCHEMA)
    suite = regression.get("suite")
    expected = SUITES.get(suite, ())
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
        points = [sample["memory"] for sample in samples if sample.get("memory")]
        points.extend(report.get("heap_phases", []))
        all_memory.extend(points)
        row = dict(source, action=touch.get("action"), application=touch.get("initial_application"),
                   visit=(step or {}).get("visit"), samples=len(samples), memory_floor=memory_floor(points),
                   display_errors=report["display_errors"], uncompleted_tiles=report["uncompleted_tiles"])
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
                    distributions.setdefault((window["mode"], field), []).append(metric)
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


def write_performance_summary(display_report: Path, observations, output: Path | None) -> Path:
    summary, inputs = summarize_performance(display_report, observations)
    output = (output or display_report.with_name("performance-summary.json")).resolve()
    if output in inputs or output.with_suffix(".tmp").resolve() in inputs:
        raise ValueError(f"{output}: summary output would overwrite an input report")
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, summary)
    print(f"{summary['suite']} · {len(summary['observations'])} observations"
          f" · {len(summary['logged_long_frames'])} logged long frames"
          f" · {len(summary['reply_audio'])} replies · {output}")
    return output
