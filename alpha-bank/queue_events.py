"""Measure elapsed and explicitly blocked waiting time on complete event observations."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from math import floor

from process_model import InputError

MINUTE_US = 60_000_000


def instant(text, label):
    if not isinstance(text, str):
        raise InputError(f"{label}: нужна дата со временем и часовым поясом.")
    try:
        # Explicit Z works on the minimum supported Python 3.10 as well.
        at = datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
        if at.tzinfo is None:
            raise ValueError
        return at.astimezone(timezone.utc)
    except (ValueError, OverflowError) as error:
        raise InputError(f"{label}: укажите дату со временем и часовым поясом, например 2026-12-01T09:00:00+03:00.") from error


def micros(delta):
    return delta // timedelta(microseconds=1)


def observe(event, label):
    ready = instant(event.get("ready_at"), label + ".ready_at")
    started = instant(event.get("started_at"), label + ".started_at")
    if started < ready:
        raise InputError(f"{label}: начало работы раньше готовности.")
    pauses = event.get("blocked", [])
    if not isinstance(pauses, list):
        raise InputError(f"{label}.blocked: передайте массив обязательных интервалов.")
    clipped = []
    for i, pause in enumerate(pauses, 1):
        field = f"{label}.blocked[{i}]"
        if not isinstance(pause, dict):
            raise InputError(f"{field}: нужны начало и конец интервала.")
        left, right = instant(pause.get("from"), field + ".from"), instant(pause.get("to"), field + ".to")
        if right < left:
            raise InputError(f"{field}: конец раньше начала.")
        left, right = max(ready, left), min(started, right)
        if left < right:
            clipped.append((left, right))
    blocked = 0
    end = ready
    for left, right in sorted(clipped):
        if right > end:
            blocked += micros(right - max(left, end))
            end = right
    return micros(started - ready), blocked


def analyze_queue_events(process, report, log):
    if not isinstance(log, dict) or log.get("process_id") != process["process_id"]:
        raise InputError("Журнал должен относиться к открытому process_id.")
    events = log.get("events")
    if not isinstance(events, list) or not events:
        raise InputError("В журнале нужен непустой список events.")
    steps = {s["step_id"]: s for s in process["steps"]}
    observations = defaultdict(list)
    seen = set()
    for i, event in enumerate(events, 1):
        label = f"Событие {i}"
        if not isinstance(event, dict):
            raise InputError(f"{label}: ожидается объект.")
        sid, case = event.get("step_id"), event.get("case_id")
        if not isinstance(sid, str) or sid not in steps or not isinstance(case, str) or not case.strip():
            raise InputError(f"{label}: нужны известный step_id и непустой case_id.")
        key = (sid, case.strip())
        if key in seen:
            raise InputError(f"{label}: пара case_id и step_id встречается повторно.")
        seen.add(key)
        observations[sid].append(observe(event, label))

    nominal = {}
    for finding in report["findings"]:
        for measure in finding["measures"]:
            h = measure["hypothesis"]
            if h and h["field"] == "waiting_min":
                nominal[finding["step_id"]] = Fraction(str(h["before_min"])) - Fraction(str(h["after_min"]))

    rows, caps = [], {}
    for sid, step in steps.items():
        sample = observations.get(sid)
        if not sample:
            continue
        count = len(sample)
        elapsed = sum(total for total, _ in sample)
        blocked = sum(pause for _, pause in sample)
        available = sorted(total - pause for total, pause in sample)
        divisor = count * MINUTE_US
        mean = Fraction(elapsed - blocked, divisor)
        if sid in nominal and mean < nominal[sid]:
            # Round a binding limit down to hundredths of a minute for form entry.
            caps[sid] = floor(mean * 100) / 100
        rows.append({"step_id": sid, "name": step["name"], "count": count, "mean_wait": elapsed / divisor,
                     "mean_blocked": blocked / divisor, "mean_available": float(mean),
                     "p90_available": available[(9 * count + 9) // 10 - 1] / MINUTE_US,
                     "nominal_min": float(nominal[sid]) if sid in nominal else None})
    return {"process_id": process["process_id"], "observations": len(seen), "stages": rows, "caps": caps}
