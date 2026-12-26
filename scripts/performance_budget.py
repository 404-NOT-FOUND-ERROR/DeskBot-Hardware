"""Apply the N32R16 tools budget to two identity-checked runs."""
from collections import Counter
from hashlib import sha256
import json

from scripts.build_log import ROOT
from scripts.display_menu_observation import TOOL_STEPS, FIRST_OPEN
from scripts.display_menu_performance import page_context

LIMITS = ROOT / "contracts/performance-budget.v1.json"
ORDER = ("failed", "warning", "pending", "passed")
MEMORY = {"internal_free": "内部 SRAM 空闲", "internal_min": "内部 SRAM 低水位",
          "dma_largest": "连续 DMA 余量", "psram_free": "PSRAM 空闲"}
AUDIO = {"first_write_ms": "回复首段写入", "max_receive_gap_ms": "收包间隔",
         "max_write_gap_ms": "播放写入间隔", "decode_errors": "解码错误",
         "missing_frames": "缺帧", "concealed_frames": "补帧", "rejected": "拒收帧",
         "empty_pcm_with_input": "有输入时播放队列见底", "written": "每段写出帧数"}
PAGES = {"menu-open": "打开木鱼", "muyu-tap": "敲木鱼", "menu-back": "回主页",
         "memo-open": "打开备忘录", "memo-back": "离开备忘录", "timer-open": "打开番茄钟",
         "timer-back": "离开番茄钟", "alarm-open": "打开闹钟", "alarm-back": "离开闹钟",
         "listening-menu-open": "聆听中打开木鱼", "listening-menu-back": "对话中回主页",
         "timer-test": "番茄钟到时", "reminder-stop": "停止提醒"}


def valid_context(step, key):
    _, action, expected = next(row for row in TOOL_STEPS if row[0] == step)
    return (key[0] == action and key[1] in ("idle", "speaking", "listening")
            and (not expected or key[1] == expected) and (step not in FIRST_OPEN or key[2] == "created")
            and key[3] == ("reminder_due" if step == "timer-test" else "touch_release"))


def evaluate(report, baseline, candidate, *, focused=()):
    raw = LIMITS.read_bytes()
    limits = json.loads(raw)
    if limits["schema"] != "deskbot.performance_limits/v1" or report["suite"] != limits["suite"]:
        raise ValueError("N32R16 performance budgets require two complete tools regressions")
    checks = []
    report["baseline_gaps"] = []
    root = candidate["display_regression"]

    def check(group, metric, label, before, value, limit, unit, source, *, floor=False,
              samples=1, needed=1, reason=None, soft=False, relative=True):
        if any(v is not None and (type(v) is not int or v < 0) for v in (before, value, limit)):
            raise ValueError(f"invalid {metric} measurement")
        status = "passed"
        if value is not None and (value < limit if floor else value > limit):
            status = "warning" if soft else "failed"
            reason = "余量低于下限" if floor else "超过上限"
        elif reason or value is None or samples < needed or before is None:
            status = "pending"
            reason = reason or ("补采候选" if value is None or samples < needed else "补采基线")
        elif relative:
            loss = before - value if floor else value - before
            noise = {"us": limits["timing_noise_us"], "ms": limits["audio_noise_ms"]}.get(unit, 0)
            if loss > noise and loss * 100 > before * limits["relative_warning_percent"]:
                status, reason = "warning", "余量下降，建议复测" if floor else "耗时增加，建议复测"
        checks.append(dict(group=group, metric=metric, label=label, baseline=before, candidate=value,
                           limit=limit, operator=">=" if floor else "<=", unit=unit, samples=samples,
                           required=needed, status=status, reason=reason or "预算内", source=source or root))

    def steps(summary):
        return {row["step"]: row for row in summary["observations"] if row["step"]}

    old, new = steps(baseline), steps(candidate)
    for field, label in (("display_errors", "显示错误"), ("uncompleted_tiles", "未完成送屏块")):
        bad = next((row["report"] for row in candidate["observations"] if row[field]), root)
        check("display", field, label, baseline[field], candidate[field], 0, "次", bad)

    # A long voice observation must not change the floor of the fixed 16 steps.
    def memory_checks(label, prefix, left, right, required):
        for field, name in MEMORY.items():
            def minimum(rows):
                values = [(row["memory_floor"][field], row["report"]) for row in rows
                          if field in row["memory_floor"]]
                return (*min(values, default=(None, None)), len(values))
            before, _, n = minimum(left)
            value, source, count = minimum(right)
            if n < required:
                report["baseline_gaps"].append(prefix + field)
            check("memory", prefix + field, label + name, before, value, limits["floors_bytes"][field], "B",
                  source, floor=True, samples=count, needed=required,
                  reason="补采基线内存" if n < required else None)

    def voice_memory(summary):
        return [dict(memory_floor=sample["memory"], report=row["report"])
                for row in summary["observations"] if row["step"] is None
                for sample in row.get("speaking_samples", [])]

    memory_checks("", "", old.values(), new.values(), len(TOOL_STEPS))
    memory_checks("说话时 · ", "speaking.", voice_memory(baseline), voice_memory(candidate), 1)

    # Keep both raw readings even when comparing them would be misleading.
    report["page_steps"] = {}
    replacements = {row["step"]: row for row in focused}
    for step, action, _ in TOOL_STEPS:
        if action == "home-tap":
            continue
        a, original = old[step], new[step]
        b = replacements.get(step, original)
        old_key, key = page_context(a), page_context(b)
        aligned = key == old_key and valid_context(step, key)
        if step in replacements and not aligned:
            raise ValueError(f"{step}: focus differs from baseline action, state, visit or origin")
        sides = [("baseline", old_key, a), ("candidate", key, b)]
        if b is not original:
            sides.append(("original", page_context(original), original))
        report["page_steps"][step] = {
            side: dict(zip(("action", "application", "visit", "origin"), context),
                       **{k: row.get("presentation", {}).get(k) for k in ("first_delay_us", "frame_delay_us")})
            for side, context, row in sides}
        for field, suffix in (("first_delay_us", "首块"), ("frame_delay_us", "整屏")):
            value = b.get("presentation", {}).get(field)
            if step in replacements and value is None:
                raise ValueError(f"{step}: missing focus timing")
            before = a.get("presentation", {}).get(field) if aligned else None
            check("page", step + "." + field, PAGES[step] + " · " + suffix, before, value,
                  limits["limits_us"][field], "us", b["report"], samples=int(value is not None),
                  reason=None if aligned else "补采相同状态和触发方式")

    for mode, label in (("idle", "待机"), ("listening", "聆听"), ("speaking", "说话")):
        data = report["face_modes"].get(mode, {}).get("active_lcd_interval", {})
        a, b = data.get("baseline") or {}, data.get("candidate") or {}
        check("face", mode, label + " · 送屏间隔", a.get("max_window_p95_us"), b.get("max_window_p95_us"),
              limits["limits_us"][mode], "us", b.get("source"),
              samples=b.get("windows", 0), reason=None if a.get("max_window_p95_us") is not None else "补采基线")

    # A timer announcement inside the automatic route is not a conversation turn.
    replies = [[r for r in s["reply_audio"] if r["step"] is None] for s in (baseline, candidate)]
    needed = limits["reply_count"]
    for field, label in AUDIO.items():
        floor = field == "written"
        limit = limits["audio_limits_ms"].get(field, int(floor))
        def worst(rows):
            samples = [(r[field], r["report"]) for r in rows if field in r]
            return (*(min if floor else max)(samples, default=(None, None)), len(samples))
        before, _, n = worst(replies[0])
        value, source, count = worst(replies[1])
        if n < needed or n < len(replies[0]):
            report["baseline_gaps"].append(field)
        reason = None
        if count < len(replies[1]) or n < len(replies[0]):
            reason = "补采完整语音指标"
        elif count < needed or n < needed:
            reason = "补采候选三轮问答" if count < needed else "补采基线三轮问答"
        timed = field in limits["audio_limits_ms"]
        check("voice", field, label, before, value, limit, "ms" if timed else "帧" if floor else "次",
              source, samples=count, needed=needed, reason=reason, floor=floor, relative=timed,
              soft=field in ("first_write_ms", "max_receive_gap_ms", "missing_frames", "concealed_frames"))

    counts = Counter(row["status"] for row in checks)
    status = next(state for state in ORDER if counts[state])
    first = next((row for row in checks if row["status"] == status and status != "passed"), None)
    return {"schema": "deskbot.performance_result/v1", "id": limits["id"],
            "policy_sha256": sha256(raw).hexdigest(), "policy": LIMITS.relative_to(ROOT).as_posix(),
            "status": status, "counts": dict(counts), "first_issue": first, "checks": checks}
