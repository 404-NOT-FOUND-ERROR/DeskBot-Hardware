"""Resume post-install checks from recorded evidence, with optional live sampling."""

import json
from pathlib import Path
from tempfile import mkdtemp

from scripts import dev_task_device as device
from scripts.build_log import ROOT, write_json
from scripts.build_recipes import digest
from scripts.display_menu_performance import (
    OBSERVATION_SCHEMA, compare_performance, read_report, summarize_performance,
)
from scripts.performance_budget import LIMITS
from scripts.display_menu_observation import FOCUS_ROUTES
from scripts.performance_retest import build_plan, target_for


def command(run_id, action):
    """Share the post-install commands between task output and the offline guide."""
    prefix = f"python scripts/dev-task.py verify {run_id}"
    if action in FOCUS_ROUTES:
        return prefix + " --live --focus " + action
    return {"verify": prefix, "tools": prefix + " --live",
            "voice": prefix + " --live --listen 300"}.get(action)


def local(path):
    p = (ROOT / path).resolve(strict=True)
    if not p.is_file() or not p.is_relative_to((ROOT / "tmp").resolve()):
        raise ValueError("expected a local evidence file under tmp")
    return p


def identity(target):
    return dict(port=target["port"], device_id=target["device_id"],
                app_elf_sha256=target["candidate_app_elf_sha256"],
                boot_id=target["observed_boot_id"], plan_id=target["installation"]["plan_id"])


def check_install(target):
    run, plan, receipt = device.installed_record(target)
    saved = target["installation"]
    if (saved["plan_id"] != plan.id or saved["boot_id"] != receipt["boot"]["hello"]["boot_id"]
            or saved["readback"] != receipt["readback"]):
        raise ValueError("the saved installation receipt has changed")
    return run


def check_saved(target, *, recompute=False):
    """Check a published checkpoint before using it, including individual step files."""
    record = target.get("verification")
    if not record:
        return
    if record["identity"] != identity(target):
        raise ValueError("verification belongs to another installation or boot")
    if json.loads(local(record["report"]).read_bytes()) != record:
        raise ValueError("verification checkpoint differs from its task")
    if (record["basic"] != target.get("regression_report")
            or record["baseline"] != target.get("comparison_baseline")
            or target.get("automatic_result") != "passed"):
        raise ValueError("verification inputs differ from this task")
    prior = record.get("prior_comparison")
    if prior and digest(local(prior["path"])) != prior["sha256"]:
        raise ValueError("previous comparison changed")
    for source, expected in {**record["files"], **record.get("outputs", {})}.items():
        if digest(local(source)) != expected:
            raise ValueError(f"verification evidence changed: {source}")
    if not recompute and record["policy_sha256"] != digest(LIMITS):
        raise ValueError("performance limits changed, run verify again to refresh the budget")


def archive(target):
    """Retain the old paths and feedback while retiring this boot's active evidence."""
    if target.get("observed_boot_id"):
        fields = ("observed_boot_id", "regression_report", "regression_report_sha256", "automatic_result",
                  "verification", "manual_acceptance", "accepted_at")
        target.setdefault("previous_checks", []).append({k: target[k] for k in fields if k in target})
        for key in fields:
            target.pop(key, None)
    target["manual_acceptance"] = {"screen": "pending", "three_round_voice": "pending"}


def diagnostic_report(path, expected, suite, observations=()):
    summary, sources = summarize_performance(path, observations)
    if summary["suite"] != suite or any(summary[k] != v for k, v in expected.items()):
        raise ValueError(f"{suite} regression belongs to another device, App, port, plan or boot")
    return summary, sources


def find_tools(run, expected):
    # The newest matching attempt counts, including an interrupted or failed attempt.
    matches = []
    for path in (run / "display-regression").glob("run-*/report.json"):
        data = json.loads(path.read_bytes())
        if data.get("suite") == "tools" and all(data.get(k) == v for k, v in expected.items()):
            matches.append((data.get("started_at", ""), path.stat().st_mtime_ns, path, data.get("result")))
    if not matches:
        return None
    _, _, path, result = max(matches)
    return path if result == "passed" else None


def validate_audio(paths):
    stamps = set()
    for path in paths:
        report = read_report(path, OBSERVATION_SCHEMA)
        if report.get("touch") or report.get("result") != "observed" or report.get("connection_error"):
            raise ValueError(f"expected an independent passive observation: {path.name}")
        replies = report.get("reply_audio", [])
        if not isinstance(replies, list):
            raise ValueError("expected a list of reply audio samples")
        for reply in replies:
            if (not isinstance(reply, dict) or "step" in reply or "report" in reply
                    or type(reply.get("written", 0)) is not int or reply.get("written", 0) < 0):
                raise ValueError("invalid reply audio sample")
            stamp = reply.get("log_ms")
            if type(stamp) is not int or stamp < 0 or stamp in stamps:
                raise ValueError("duplicate or invalid audio timestamp within one boot")
            stamps.add(stamp)


def paths(saved, supplied):
    return list(dict.fromkeys(local(p) for p in [*saved, *supplied]))


def next_action(record):
    if not record["tools"]:
        return "tools"
    budget = record.get("budget")
    if budget and budget["status"] in ("failed", "warning"):
        return "review"
    if record["replies"] < record["required"]:
        return "voice"
    if not budget:
        return "baseline"
    if budget["status"] == "pending":
        return "compare"
    return "feedback"


def prior_comparison(previous, record):
    """Reuse the *same* previous measurement across repeated offline evaluations."""
    if (not (previous.get("comparison") or previous.get("tools_retry")) or previous["baseline"] != record["baseline"]
            or previous["policy_sha256"] != record["policy_sha256"]):
        return None
    changed = any(previous.get(key) != record.get(key) for key in ("tools", "observations", "focused"))
    if changed and previous.get("comparison"):
        ref = previous["comparison"]
        entry = dict(path=ref, sha256=previous["outputs"][ref])
    else:
        entry = previous.get("prior_comparison")
    if not entry:
        return None
    ref = local(entry["path"])
    if digest(ref) != entry["sha256"]:
        raise ValueError("previous comparison changed")
    old = json.loads(ref.read_bytes())
    if not old.get("page_steps"):
        return None
    if (old.get("device_id") != record["identity"]["device_id"] or
            any(old["candidate"][k] != record["identity"][k] for k in ("boot_id", "app_elf_sha256", "port", "plan_id"))):
        raise ValueError("previous comparison belongs to another installation")
    record["prior_comparison"] = entry
    return old


def evaluate(path, manifest, *, display_report=None, observations=(), baseline_report=None,
             baseline_observations=(), restarting_tools=False, focus_report=None):
    """Compute one checkpoint without opening a port or changing the raw reports."""
    d = manifest["device"]
    run = check_install(d)
    expected = identity(d)
    previous = d.get("verification", {})
    check_saved(d, recompute=True)
    basic = local(d["regression_report"])
    if (not basic.is_relative_to((run / "display-regression").resolve())
            or d.get("automatic_result") != "passed" or d["regression_report_sha256"] != digest(basic)):
        raise ValueError("basic regression receipt missing or changed")
    _, sources = diagnostic_report(basic, expected, "basic")
    saved = d.get("comparison_baseline", {})
    base = baseline_report or saved.get("report")
    same_base = base and saved.get("report") and local(base) == local(saved["report"])
    before = paths(saved.get("observations", ()) if same_base else (), baseline_observations)
    if before and not base:
        raise ValueError("baseline observations require a baseline tools report")
    reference = None
    if base:
        base = local(base)
        validate_audio(before)
        ref, inputs = summarize_performance(base, before)
        if (ref["suite"] != "tools" or ref["port"] != d["port"] or ref["device_id"] != d["device_id"]
                or ref["boot_id"] == expected["boot_id"]):
            raise ValueError("baseline requires an independent tools run on this same device and port")
        sources.update(inputs)
        reference = dict(report=device.relative(base), observations=[device.relative(p) for p in before])
    # A requested rerun supersedes the last success even if USB drops before
    # the first step produces a report. Only a new tools receipt closes it.
    retry = restarting_tools or (previous.get("tools_retry") and not display_report)
    tools = None if retry else display_report or previous.get("tools") or find_tools(run, expected)
    voice = paths(previous.get("observations", ()), observations)
    validate_audio(voice)
    required = json.loads(LIMITS.read_bytes())["reply_count"]
    record = dict(identity=expected, basic=device.relative(basic), tools=None, replies=0, required=required,
                  observations=[device.relative(p) for p in voice], baseline=reference, budget=None,
                  policy_sha256=digest(LIMITS))
    summary = comparison = None
    if tools:
        tools = local(tools)
        if not tools.is_relative_to((run / "display-regression").resolve()):
            raise ValueError("tools report must come from this task's installation")
        summary, inputs = diagnostic_report(tools, expected, "tools", voice)
        sources.update(inputs)
        record["tools"] = device.relative(tools)
        record["replies"] = sum(r["step"] is None and r.get("written", 0) > 0 for r in summary["reply_audio"])
        if base:
            focused = {}
            if previous.get("tools") == record["tools"] and previous.get("baseline") == reference:
                focused.update(previous.get("focused", {}))
            if focus_report:
                step, path_to_report = focus_report
                if step not in FOCUS_ROUTES:
                    raise ValueError("unknown focus step")
                focused[step] = device.relative(local(path_to_report))
            selected = []
            if focused:
                record["focused"] = focused
                base_rows = {row["step"]: row for row in ref["observations"]}
                for step, file in focused.items():
                    raw = local(file)
                    if not raw.is_relative_to((run / "display-regression").resolve()):
                        raise ValueError("focus report must come from this installation")
                    target_state = base_rows[step]["application"]
                    detail, reports = summarize_performance(raw, focus=(step, target_state))
                    if any(detail[k] != v for k, v in expected.items()) or sources & reports:
                        raise ValueError("focus report must be independent and match this installation and boot")
                    sources.update(reports)
                    selected.append(next(r for r in detail["observations"] if r["step"] == step))
            comparison, _ = compare_performance(base, tools, baseline_observations=before,
                                                candidate_observations=voice, budget=True, focused=selected)
            prior = prior_comparison(previous, record)
            if focused:
                comparison["focused"] = focused
            if prior:
                comparison["retest"] = build_plan(comparison, prior)
            record["retest"] = comparison["retest"]
            budget = comparison["budget"]
            record["budget"] = {k: budget[k] for k in ("status", "counts", "first_issue")}
    elif retry:
        record["tools_retry"] = True
        if reference and previous.get("baseline") == reference:
            prior_comparison(previous, record)
        # Keep only observations already verified for this boot. The summary
        # and comparison will be recomputed against the next complete route.
        if record["observations"] != previous["observations"]:
            raise ValueError("resume the pending tools run before adding observations")
        sources.update(voice)
        record["replies"] = previous["replies"]
    elif voice:
        raise ValueError("record the current boot's tools run before attaching observations")
    if focus_report and not comparison:
        raise ValueError("focus needs the current tools and baseline reports")
    record["next"] = next_action(record)
    record["files"] = {device.relative(p): digest(local(p)) for p in sorted(sources)}
    if previous and all(previous.get(k) == v for k, v in record.items()):
        return previous
    folder = Path(mkdtemp(prefix="verification-", dir=path.parent))
    for name, data in (("summary", summary), ("comparison", comparison)):
        if data is not None:
            destination = folder / f"performance-{name}.json"
            write_json(destination, data)
            record[name] = device.relative(destination)
    record["outputs"] = {record[key]: digest(local(record[key]))
                         for key in ("summary", "comparison") if key in record}
    record["report"] = device.relative(folder / "report.json")
    write_json(folder / "report.json", record)
    if reference:
        d["comparison_baseline"] = reference
    if previous:
        d.setdefault("verification_history", []).append(previous["report"])
    d["verification"] = record
    write_json(path, manifest)
    return record


def verify_fresh_identity(manifest, run):
    target = manifest["device"]
    check_install(target)
    result = device.capture_identity(target["port"], 16, run, expected_device=target["device_id"],
                                     expected_app=target["candidate_app_elf_sha256"])
    if result["usb_key"] != target["usb_key"]:
        raise ValueError("the connected USB head differs from the installed one")
    if result["hello"]["boot_id"] != target.get("observed_boot_id"):
        archive(target)
        for stage in manifest["stages"]:
            if stage["id"] in ("device-reconnect", "device-regression"):
                stage["state"] = "pending"
        return False
    return True


def focus_request(record, step):
    if not record.get("comparison") or step not in FOCUS_ROUTES:
        raise ValueError("focus requires a same-boot tools comparison and a known action")
    report = json.loads(local(record["comparison"]).read_bytes())
    return step, target_for(report, step)


def run_tools(target, focus=None):
    run = check_install(target)
    reviewed = device.ReviewedTrial(ROOT, json.loads((run / "wifi-pins.json").read_bytes()))
    result = device.deployment_module().verify_display(
        run, reviewed, reviewed.check_build_evidence(), require_install_boot=False, suite="tools",
        focus=focus, expected_boot=target["observed_boot_id"])
    if result.get("result") != "passed":
        step = result.get("failed_step", "tools")
        reason = result.get("reason", "incomplete")
        hint = " · 未等到目标状态，请回到主页待机后重试" if reason == "touch_precondition_unmet" else ""
        raise ValueError(f"{step}: {reason}{hint} · {result.get('report')}")
    return Path(result["report"])


def listen(target, folder, seconds):
    from scripts.display_menu_observation import capture_observation

    report = capture_observation(target["port"], seconds, folder,
                                 expected_app=target["candidate_app_elf_sha256"],
                                 expected_device=target["device_id"], expected_boot=target["observed_boot_id"])
    if report.get("result") != "observed":
        raise ValueError(f"observation incomplete ({report.get('result')}): {device.relative(folder)}")
    return folder / "report.json"
