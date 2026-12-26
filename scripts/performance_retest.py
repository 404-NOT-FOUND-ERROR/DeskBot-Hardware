"""Turn a performance comparison into the same retest instructions for CLI and ESPDesign."""
from scripts.display_menu_observation import FOCUS_ROUTES, FIRST_OPEN
from scripts.performance_budget import ORDER, PAGES, valid_context

STATES = {"idle": "待机", "listening": "聆听", "speaking": "说话"}
TITLES = {"voice": "听小智回答", "tools": "检查工具与送屏", "baseline": "补齐对照记录"}
CONTEXT = ("action", "application", "visit", "origin")


def page_key(sample):
    return tuple(sample.get(k) for k in CONTEXT)


def describe(sample):
    state = STATES.get(sample.get("application"), "状态待查")
    origin = {"touch_release": "触摸松开", "reminder_due": "计时结束"}.get(sample.get("origin"), "触发待查")
    visit = {"created": " · 首次创建", "reused": " · 复用控件"}.get(sample.get("visit"), "")
    return f"{state} · {origin}{visit}"


def target_for(report, step):
    """Only a measured, valid baseline can supply a flexible trigger."""
    if step not in FOCUS_ROUTES:
        raise ValueError("unknown focused action")
    sample = report["page_steps"][step]["baseline"]
    if (not valid_context(step, page_key(sample)) or sample["visit"] is not None
            or any(type(sample.get(k)) is not int or sample[k] < 0 for k in ("first_delay_us", "frame_delay_us"))):
        raise ValueError(f"{step}: incomplete baseline trigger or timing")
    return sample["application"]


def route(report, row):
    group, metric = row["group"], row["metric"]
    if group == "page":
        step, field = metric.split(".")
        sample = report["page_steps"][step]["baseline"]
        if not valid_context(step, page_key(sample)) or sample.get(field) is None:
            return "baseline"
        if step in FOCUS_ROUTES:
            try:
                target_for(report, step)
            except ValueError:
                return "baseline"
        return step
    if metric in report.get("baseline_gaps", ()) or row["baseline"] is None:
        return "baseline"
    if group == "voice" or metric.startswith("speaking.") or (group == "face" and metric != "idle"):
        return "voice"
    if group == "display" and row["source"] in report["candidate"].get("extra_observations", ()):
        return "voice"
    return "tools"


def instruction(key, report):
    if key == "baseline":
        return "补齐同一台设备另一次开机的工具和独立问答记录，重新核对基线。", None
    if key == "voice":
        return "点脸连问两句，结束对话再开聊，问第三句。留出聆听和说话的时间，观察字幕、声音首尾和续听。", "voice"
    if key in FOCUS_ROUTES:
        state = target_for(report, key)
        intro = ("从主页开聊，进入木鱼页。" if key == "listening-menu-back"
                 else "从主页启动一分钟测试计时，等到时页出现。")
        if state == "speaking" and key == "listening-menu-back":
            intro += "看到提示后说一句话。"
        return intro + f"小智进入{STATES[state]}状态后，Agent 执行「{PAGES[key]}」，最后回到待机。", key
    if key in FIRST_OPEN:
        return "在新一次开机后从主页走完工具路线，保留控件创建前后的内存记录。", "tools"
    return "从新一次开机的主页开始，完整采集工具路线，核对各步内存和画面。", "tools"


def build_plan(report, previous=None):
    """Retain a resolved item alongside the outstanding ones for its follow-up."""
    rows = report["budget"]["checks"]
    old = {(r["group"], r["metric"]): r for r in previous["budget"]["checks"]} if previous else {}
    groups = {}
    for row in sorted(rows, key=lambda r: ORDER.index(r["status"])):
        group, metric = row["group"], row["metric"]
        prior = old.get((group, metric))
        focused = group == "page" and metric.split(".")[0] in report.get("focused", {})
        if row["status"] == "passed" and (not prior or prior["status"] == "passed") and not focused:
            continue
        key = route(report, row)
        if key not in groups:
            tip, method = instruction(key, report)
            groups[key] = dict(id=key, title=PAGES.get(key) or TITLES[key], status=row["status"],
                               tip=tip, method=method, metrics=[])
        item = groups[key]
        fields = ("group", "metric", "label", "status", "unit", "limit", "operator", "samples",
                  "required", "reason", "source", "baseline", "candidate")
        measure = {k: row[k] for k in fields}
        measure.update(previous=None, delta=None, baseline_delta=None, missing=max(0, row["required"] - row["samples"]))
        complete = row["candidate"] is not None and not measure["missing"]
        if group == "page":
            step, field = metric.split(".")
            pair = report["page_steps"][step]
            baseline, current = pair["baseline"], pair["candidate"]
            if focused and prior and prior["source"] == row["source"]:
                # Updating another action must not compare this page with itself.
                prior = None
            measure["baseline"] = baseline.get(field)
            item.update(target=describe(baseline), current=describe(current), trigger=baseline["action"])
            if page_key(baseline) != page_key(current):
                if baseline["application"] != current["application"]:
                    item["mismatch"] = (f"基线在{STATES.get(baseline['application'], '未知状态')}，"
                                        f"本版在{STATES.get(current['application'], '未知状态')}。")
                else:
                    item["mismatch"] = "触发方式或控件创建情况不同。"
                measure["missing"] = 1
        if complete and not measure["missing"] and row["baseline"] is not None and metric not in report.get("baseline_gaps", ()):
            measure["baseline_delta"] = row["candidate"] - row["baseline"]
        if focused and not prior:
            old_action = next((a for a in (previous or {}).get("retest", {}).get("actions", [])
                               if a["id"] == key), None)
            old_measure = next((m for m in (old_action or {}).get("metrics", [])
                                if m["metric"] == metric and m["source"] == row["source"]), None)
            if old_measure:
                item["prior_state"] = old_action.get("prior_state")
                for name in ("previous", "previous_source", "delta", "note"):
                    if name in old_measure:
                        measure[name] = old_measure[name]
            else:
                original = pair["original"]
                measure["previous"] = original.get(field)
                measure["previous_source"] = report["candidate"]["display_regression"]
                item["prior_state"] = describe(original)
                if page_key(original) != page_key(current):
                    measure["note"] = "前后场景不同"
                elif measure["previous"] is not None:
                    measure["delta"] = row["candidate"] - measure["previous"]
        if prior:
            measure["previous"] = prior["candidate"]
            measure["previous_source"] = prior["source"]
            if group == "page":
                left = previous["page_steps"][step]["candidate"]
                item["prior_state"] = describe(left)
                comparable = page_key(left) == page_key(current) and valid_context(step, page_key(left))
                fresh = prior["source"] != row["source"]
            else:
                comparable = True
                # Extra replies extend one aggregate. They do not constitute an independent repeat.
                a, b = previous["candidate"], report["candidate"]
                fresh = (a["display_regression"] != b["display_regression"] and
                         (group == "memory" and not metric.startswith("speaking.") or
                          not set(a.get("extra_observations", ())) & set(b.get("extra_observations", ()))))
            if not comparable:
                measure["note"] = "前后场景不同"
            elif not complete or prior["candidate"] is None or prior["samples"] < prior["required"]:
                measure["note"] = "样本待补齐"
            elif not fresh:
                measure["note"] = "沿用或累计样本"
            else:
                measure["delta"] = row["candidate"] - prior["candidate"]
        item["metrics"].append(measure)
    return {"schema": "deskbot.performance_retest/v1", "actions": list(groups.values())}


def compact(record):
    """Keep terminal output short. Full per-metric evidence stays in the checkpoint."""
    result = {k: v for k, v in record.items() if k not in ("files", "outputs", "identity", "retest")}
    if record.get("retest"):
        result["retest"] = [
            {k: v for k, v in action.items() if k != "metrics"} |
            {"count": len(action["metrics"]), "first": action["metrics"][0]}
            for action in record["retest"]["actions"]]
    return result
