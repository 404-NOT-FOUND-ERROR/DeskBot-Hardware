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
        return replay_trace(chunks, scenario, app, side=side, base_lines=base, evidence=evidence)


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
        examples.append(dict(id=item["id"], label=item["label"], report=report))
    return dict(source_kind=inputs["source_kind"], description=inputs["description"],
                source=source, contract=build_contract(), examples=examples)
