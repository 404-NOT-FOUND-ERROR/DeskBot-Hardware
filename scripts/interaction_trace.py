"""Resolve registered interaction paths and replay their bounded console evidence."""

from __future__ import annotations

from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import re

from protocol.interaction_trace import InteractionObservation, SCENARIOS, summarize
from scripts.build_log import ROOT
from scripts.dev_module_checks import load_modules


REPORT_SCHEMA = "deskbot.interaction_trace/v1"
CONTRACT_SCHEMA = "deskbot.interaction_trace_contract/v1"
OUTBOX_SCHEMA = "deskbot.head-touch-outbox/v1"
MAX_OUTBOX_EVENTS = 256
MAX_OUTBOX_BYTES = 262_144


def build_contract(scenario=None):
    module = load_modules()["daily-interaction"]
    if scenario is not None and scenario not in SCENARIOS:
        raise ValueError(f"unknown interaction scenario: {scenario}")
    common = [
        dict(id="device_observation", label="装机身份", owner="USB 设备会话", source="device_identity"),
        dict(id="isolated_trial", label="单次触发窗口", owner="电脑端回放", source="trace_reporter"),
    ]
    scenarios = {}
    for name in SCENARIOS if scenario is None else (scenario,):
        definition = module["scenarios"][name]
        steps = [{**step, "source": module["sources"][step["source"]]}
                 for step in common + definition["trace_steps"]]
        scenarios[name] = dict(title=definition["title"], precondition=definition["precondition"],
                               expectations=definition["expectations"], steps=steps)
    return dict(schema=CONTRACT_SCHEMA, module_id=module["id"],
                source="contracts/dev-modules.v1.json", scenarios=scenarios)


def select_step(document, step):
    if step is None:
        return document
    if document["schema"] == REPORT_SCHEMA:
        matches = [row for row in document["steps"] if row["id"] == step]
        if not matches:
            raise ValueError(f"unknown trace step: {step}")
        return {**document, "steps": matches}
    scenarios = {name: {**row, "steps": [item for item in row["steps"] if item["id"] == step]}
                 for name, row in document["scenarios"].items()
                 if any(item["id"] == step for item in row["steps"])}
    if not scenarios:
        raise ValueError(f"unknown trace step: {step}")
    return {**document, "scenarios": scenarios}


def _event_key(event):
    try:
        identity = [event[key] for key in ("device_id", "boot_id", "firmware_sha256", "uptime_ms")]
    except KeyError:
        raise ValueError("head_touch_outbox_identity_invalid") from None
    if (not isinstance(identity[0], str) or not re.fullmatch(r"device-[a-f0-9]{32}", identity[0])
            or not isinstance(identity[1], str) or not re.fullmatch(r"boot-[a-f0-9]{32}", identity[1])
            or not isinstance(identity[2], str) or not re.fullmatch(r"[a-f0-9]{64}", identity[2])
            or type(identity[3]) is not int or identity[3] < 0):
        raise ValueError("head_touch_outbox_identity_invalid")
    digest = sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()
    return digest, "head-touch:" + digest


def _validate_outbox(document):
    if not isinstance(document, dict) or document.get("schema") != OUTBOX_SCHEMA:
        raise ValueError("head_touch_outbox_schema_invalid")
    events = document.get("events")
    if not isinstance(events, list) or len(events) > MAX_OUTBOX_EVENTS:
        raise ValueError("head_touch_outbox_events_invalid")
    if (type(document.get("truncated", False)) is not bool
            or type(document.get("omitted_records", 0)) is not int
            or document.get("omitted_records", 0) < 0):
        raise ValueError("head_touch_outbox_limit_invalid")
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("head_touch_outbox_record_invalid")
        digest, event_id = _event_key(event)
        if (event.get("event_id") != event_id or not isinstance(event.get("observed_at"), str)
                or event.get("status") not in ("pending", "recorded", "expired")
                or type(event.get("attempts")) is not int or event["attempts"] < 0):
            raise ValueError("head_touch_outbox_record_invalid")
        receipt = event.get("receipt")
        if receipt is not None and not isinstance(receipt, dict):
            raise ValueError("head_touch_outbox_receipt_invalid")
        if event["status"] == "recorded" and (not isinstance(receipt, dict)
                or receipt.get("status") != "recorded" or receipt.get("event_id") != event_id):
            raise ValueError("head_touch_outbox_receipt_mismatch")
        if event["status"] != "recorded" and receipt is not None:
            raise ValueError("head_touch_outbox_receipt_state_invalid")
    return events


def _refresh_result(report):
    missing = next((row for row in report["steps"] if row["status"] != "observed"), None)
    statuses = {row["status"] for row in report["steps"]}
    report["first_missing_step"] = missing["id"] if missing else None
    report["result"] = ("inconclusive" if "inconclusive" in statuses else "failed" if "failed" in statuses
                        else "pending" if missing else "observed")
    report["reason"] = missing["reason"] if missing else "all_steps_observed"
    return report


def attach_touch_outbox(report, document, *, source_sha256=None, source=None):
    """Join one registered touch-chat replay to the matching local queue record."""
    if report.get("scenario_id") != "touch-chat":
        raise ValueError("--outbox applies to the touch-chat scenario")
    events = _validate_outbox(document)
    definitions = build_contract("touch-chat")["scenarios"]["touch-chat"]["steps"]
    steps_by_id = {row["id"]: row for row in report["steps"]}
    gestures = steps_by_id["head_gesture"]["events"]
    identity = report.get("identity")
    if len(gestures) != 1 or not identity:
        if not gestures:
            reason, status = "touch_gesture_not_observed", "pending"
        elif len(gestures) > 1:
            reason, status = "multiple_touch_gestures", "inconclusive"
        else:
            reason, status = "device_identity_unavailable", "inconclusive"
        queue_step = dict(status=status, reason=reason, events=[])
        receipt_step = dict(status="pending", reason="awaiting_matching_outbox_event", events=[])
    else:
        same_device = [event for event in events
                       if event["device_id"] == identity["device_id"]
                       and event["boot_id"] == identity["boot_id"]
                       and event["firmware_sha256"] == identity["app_elf_sha256"]]
        matching = [event for event in same_device if event["uptime_ms"] == gestures[0]["log_ms"]]
        if len(matching) == 1:
            event = matching[0]
            queue_event = {key: event[key] for key in (
                "event_id", "device_id", "boot_id", "firmware_sha256", "uptime_ms", "observed_at", "status")}
            queue_step = dict(status="observed", reason="same_event_in_outbox", events=[queue_event])
            if event["status"] == "recorded":
                receipt_step = dict(status="observed", reason="idempotent_receipt_matched", events=[
                    {"event_id": event["event_id"], "status": event["receipt"]["status"],
                     "attempts": event["attempts"]}])
            elif event["status"] == "expired":
                receipt_step = dict(status="failed", reason="event_expired", events=[
                    {"event_id": event["event_id"], "status": "expired", "attempts": event["attempts"]}])
            else:
                receipt_step = dict(status="pending", reason="awaiting_network_receipt", events=[
                    {"event_id": event["event_id"], "status": "pending", "attempts": event["attempts"]}])
        elif len(matching) > 1:
            queue_step = dict(status="inconclusive", reason="duplicate_event_identity", events=[])
            receipt_step = dict(status="inconclusive", reason="duplicate_event_identity", events=[])
        elif same_device:
            queue_step = dict(status="inconclusive",
                              reason="outbox_history_truncated" if document.get("truncated") else "touch_uptime_mismatch",
                              events=[
                {"event_id": event["event_id"], "uptime_ms": event["uptime_ms"], "status": event["status"]}
                for event in same_device[:16]])
            receipt_step = dict(status="pending", reason="awaiting_matching_touch_event", events=[])
        elif document.get("truncated"):
            queue_step = dict(status="inconclusive", reason="outbox_history_truncated", events=[])
            receipt_step = dict(status="pending", reason="awaiting_matching_outbox_event", events=[])
        else:
            queue_step = dict(status="pending", reason="matching_outbox_event_missing", events=[])
            receipt_step = dict(status="pending", reason="awaiting_matching_outbox_event", events=[])
    for step_id, result in (("client_queue", queue_step), ("network_receipt", receipt_step)):
        definition = next(row for row in definitions if row["id"] == step_id)
        replacement = {**definition, **result}
        index = next((i for i, row in enumerate(report["steps"]) if row["id"] == step_id), None)
        if index is None:
            report["steps"].append(replacement)
        else:
            report["steps"][index] = replacement
    report["correlation"] = "device_boot_app_and_touch_uptime"
    if source_sha256 is None:
        source_sha256 = sha256(json.dumps(document, ensure_ascii=False, sort_keys=True,
                                          separators=(",", ":")).encode()).hexdigest()
    report["source_sha256"]["outbox"] = source_sha256
    if source:
        report.setdefault("evidence", {})["outbox_report"] = source
    return _refresh_result(report)


def replay_trace(body_chunks, scenario, app, *, side=None, base_lines=None, evidence=None):
    if not re.fullmatch(r"[a-f0-9]{64}", app):
        raise ValueError("--app requires the complete lowercase App ELF SHA-256")
    contract = build_contract(scenario)
    observation = InteractionObservation(app, clock=lambda: 0)
    observation.link("connected", reason="interaction_trace_replay")
    body_hash, base_hash = sha256(), sha256()
    for chunk in body_chunks:
        body_hash.update(chunk)
        observation.feed(chunk)

    def hashed_base():
        for line in base_lines:
            base_hash.update(line)
            yield line

    base = hashed_base() if base_lines is not None else None
    facts = summarize(observation, scenario, side=side, base_lines=base)
    if base is not None:
        for _ in base:
            pass
    steps = []
    for definition in contract["scenarios"][scenario]["steps"]:
        result = facts.get(definition["id"], dict(status="pending", reason="awaiting_evidence", events=[]))
        steps.append({**definition, **result})
    missing = next((row for row in steps if row["status"] != "observed"), None)
    statuses = {row["status"] for row in steps}
    result = ("inconclusive" if "inconclusive" in statuses else "failed" if "failed" in statuses
              else "pending" if missing else "observed")
    return dict(schema=REPORT_SCHEMA, module_id="daily-interaction", scenario_id=scenario,
                title=contract["scenarios"][scenario]["title"], result=result,
                first_missing_step=missing["id"] if missing else None,
                reason=missing["reason"] if missing else "all_steps_observed",
                identity=observation.identity, expected_app_elf_sha256=app, speaker_side=side,
                correlation="single_trigger_log_window", steps=steps,
                source_sha256=dict(body=body_hash.hexdigest(), base=base_hash.hexdigest() if base is not None else None),
                evidence=evidence or {}, unscoped_events=observation.unscoped_events,
                dropped_lines=observation.dropped_lines)


def replay_files(log, scenario, app, *, side=None, base_log=None):
    with ExitStack() as resources:
        body = resources.enter_context(Path(log).open("rb"))
        base = resources.enter_context(Path(base_log).open("rb")) if base_log is not None else None
        chunks = iter(lambda: body.read(4096), b"")
        evidence = dict(body_log=str(Path(log).resolve()),
                        base_log=str(Path(base_log).resolve()) if base_log is not None else None)
        report = replay_trace(chunks, scenario, app, side=side, base_lines=base, evidence=evidence)
    return report


def replay_files_with_outbox(log, scenario, app, outbox_path, *, side=None, base_log=None):
    report = replay_files(log, scenario, app, side=side, base_log=base_log)
    path = Path(outbox_path)
    try:
        size = path.stat().st_size
    except OSError as error:
        raise ValueError(f"head_touch_outbox_read_failed: {type(error).__name__}") from None
    if size > MAX_OUTBOX_BYTES:
        raise ValueError("head_touch_outbox_size_limit")
    try:
        raw = path.read_bytes()
        document = json.loads(raw)
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"head_touch_outbox_read_failed: {type(error).__name__}") from None
    return attach_touch_outbox(report, document, source_sha256=sha256(raw).hexdigest(), source=str(path.resolve()))


def example_outbox(identity, uptime_ms, *, status="recorded"):
    event = dict(device_id=identity["device_id"], boot_id=identity["boot_id"],
                 firmware_sha256=identity["app_elf_sha256"], uptime_ms=uptime_ms,
                 observed_at="2026-12-24T12:00:00.000+00:00", status=status, attempts=1)
    _, event_id = _event_key(event)
    event["event_id"] = event_id
    event["receipt"] = {"status": "recorded", "event_id": event_id} if status == "recorded" else None
    return dict(schema=OUTBOX_SCHEMA, events=[event], counts={status: 1}, truncated=False, omitted_records=0)


def guide_examples():
    source = "docs/esp-design/interaction-trace-examples.json"
    inputs = json.loads((ROOT / source).read_bytes())
    hello = ("I (1000) DeskBotLink: " + json.dumps(inputs["hello"]) + "\n").encode("utf-8")
    examples = []
    for item in inputs["examples"]:
        lines = [(line + "\n").encode("utf-8") for line in item["body_lines"]]
        base = [(line + "\n").encode("utf-8") for line in item["base_lines"]] if "base_lines" in item else None
        report = replay_trace([hello, *lines], item["scenario_id"], inputs["hello"]["firmware"]["app_elf_sha256"],
                              side=item.get("speaker_side"), base_lines=base,
                              evidence=dict(example_source=source, example_id=item["id"]))
        if item.get("outbox_uptime_ms") is not None:
            report = attach_touch_outbox(report,
                                         example_outbox(report["identity"], item["outbox_uptime_ms"]))
        examples.append(dict(id=item["id"], label=item["label"], report=report))
    return dict(source_kind=inputs["source_kind"], description=inputs["description"],
                source=source, contract=build_contract(), examples=examples)
