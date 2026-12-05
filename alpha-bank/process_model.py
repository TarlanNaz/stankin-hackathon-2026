"""Validation and comparison for the linear process format supplied with the case."""

from __future__ import annotations

import math

from app.kpi import KpiRangeError, kpi_from_totals, metric_delta
from app.validator import validate_process as check_process, validate_scenario_schema

MANUAL = {"manual", "none"}


class InputError(ValueError):
    pass


def require_valid(errors):
    if errors:
        messages = [f"{error.field}: {error.message}" for error in errors[:5]]
        if len(errors) > len(messages):
            messages.append(f"Ещё ошибок: {len(errors) - len(messages)}.")
        raise InputError("\n".join(messages))


def empty_scenario(process):
    return {"scenario_id": "draft", "process_id": process["process_id"],
            "name": "Рабочий сценарий", "step_overrides": []}


def step_times(step, override):
    result = {}
    for kind in ("processing", "waiting"):
        field = kind + "_min"
        if field in override:
            result[field] = override[field]
        else:
            result[field] = step[field] * override.get(kind + "_factor", 1)
    return result


def measure_steps(steps, context):
    active = math.fsum(step["processing_min"] for step in steps)
    waiting = math.fsum(step["waiting_min"] for step in steps)
    return kpi_from_totals(active, waiting, context["monthly_volume"], context["hourly_cost_rub"])


def metrics(steps, context):
    return measure_steps(steps, context).indicators()


def validate_source(process):
    require_valid(check_process(process).errors)


def compare(process, scenario=None):
    validate_source(process)
    return compare_validated(process, scenario)


def compare_validated(process, scenario=None):
    """Compare a scenario against a source already validated in this request."""
    if scenario is None:
        scenario = empty_scenario(process)
    require_valid(validate_scenario_schema(scenario))
    if scenario["process_id"] != process["process_id"]:
        raise InputError(f"process_id: сценарий относится к другому процессу ({scenario['process_id']}).")

    originals = {step["step_id"]: step for step in process["steps"]}
    overrides = {}
    for edit in scenario["step_overrides"]:
        sid = edit["step_id"]
        if sid not in originals:
            raise InputError(f"step_id: неизвестный этап {sid}.")
        if sid in overrides:
            raise InputError(f"step_id: этап {sid} указан дважды.")
        overrides[sid] = edit
        for field in ("processing_assumption", "waiting_assumption", "rationale"):
            if field in edit and not edit[field].strip():
                raise InputError(f"Этап {sid}: заполните {field}.")
        policy = originals[sid]["automation_policy"]
        technology = edit["technology"]
        if policy == "manual_only" and technology not in MANUAL:
            raise InputError(f"Этап {sid} выполняется вручную. Выберите manual или none.")
        needs_review = (policy == "human_review" and technology not in MANUAL) or technology == "ocr_llm_human_review"
        if needs_review and not edit.get("human_control", "").strip():
            raise InputError(f"Этап {sid}: укажите в human_control, кто и как проверяет результат.")
    context = {k: process[k] for k in ("monthly_volume", "hourly_cost_rub")}
    context.update(scenario.get("comparison_context", {}))
    steps = []
    try:
        for sid, step in originals.items():
            edit = overrides.get(sid, {})
            times = step_times(step, edit)
            if step["automation_policy"] == "manual_only" and times["processing_min"] < step["processing_min"]:
                raise InputError(f"Этап {sid} выполняется вручную. Сохраните исходное время работы или увеличьте его.")
            steps.append({**step, **times, "technology": edit.get("technology", "none"),
                          "rationale": edit.get("rationale", "Сохраняются исходные условия выполнения этапа.")})
        baseline = measure_steps(process["steps"], context)
        projected = measure_steps(steps, context)
        before, after = baseline.indicators(), projected.indicators()
        waiting_cut = math.fsum(max(0, original["waiting_min"] - edited["waiting_min"])
                                for original, edited in zip(process["steps"], steps))
        delta = metric_delta(baseline, projected).to_dict()
        sensitivity = {"planned_waiting_cut": waiting_cut, "cycle_without_waiting_cuts": after["cycle_minutes"] + waiting_cut}
        if not all(math.isfinite(value) for value in sensitivity.values()):
            raise OverflowError
    except (OverflowError, KpiRangeError) as error:
        raise InputError("Числа слишком велики для расчёта. Проверьте длительности, объём и ставку.") from error
    return {"scenario": scenario, "context": context, "steps": steps,
            "as_is": before, "to_be": after, "delta": delta, "sensitivity": sensitivity}
