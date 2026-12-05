"""Choose stages for a pilot under the additive hypotheses of the linear process model."""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

from process_model import InputError
from robust_pilot import Option, solve


@dataclass
class Candidate:
    step_id: str
    name: str
    work: Fraction
    wait: Fraction
    measures: list

    @property
    def gain(self):
        return self.work + self.wait


def candidates_for(process, report, objective):
    findings = {finding["step_id"]: finding for finding in report["findings"]}
    candidates = []
    for step in process["steps"]:
        sid = step["step_id"]
        finding = findings.get(sid)
        if finding is None:
            continue
        measures = []
        work = wait = Fraction(0)
        for measure in finding["measures"]:
            hypothesis = measure["hypothesis"]
            if not hypothesis:
                continue
            gain = Fraction(str(hypothesis["before_min"])) - Fraction(str(hypothesis["after_min"]))
            if gain <= 0:
                continue
            if hypothesis["field"] == "processing_min":
                work += gain
            elif hypothesis["field"] == "waiting_min" and objective == "cycle":
                wait += gain
            else:
                continue
            measures.append({"step_id": sid, "technology": measure["technology"]})
        if measures:
            candidates.append(Candidate(sid, step["name"], work, wait, measures))
    # Stable ties retain the route order. Equal cycle gains favour the larger labour saving.
    return sorted(candidates, key=lambda row: (row.gain, row.work), reverse=True)


def minutes(value, label):
    if type(value) not in (int, float) or (isinstance(value, float) and not isfinite(value)) or value < 0:
        raise InputError(label + " должно быть конечным неотрицательным числом.")
    return Fraction(str(value))


def queue_options(candidates, risk, effort, step_count):
    if risk is None:
        risk = {}
    if not isinstance(risk, dict) or set(risk) - {"failures", "bounds"}:
        raise InputError("Проверьте параметры неопределённости очередей.")
    failures = risk.get("failures", 0)
    if type(failures) is not int or not 0 <= failures <= step_count:
        raise InputError("Число очередей с риском срыва должно быть целым от нуля до числа этапов.")
    bounds = risk.get("bounds", {})
    eligible = {row.step_id for row in candidates if row.wait > 0}
    if not isinstance(bounds, dict) or set(bounds) - eligible:
        raise InputError("Границы ожидания допустимы только для этапов с гипотезой по очереди.")
    options = []
    for row in candidates:
        limits = bounds.get(row.step_id, {})
        if not isinstance(limits, dict) or set(limits) - {"low", "high"}:
            raise InputError(f"Этап {row.step_id}: проверьте границы сокращения очереди.")
        low = minutes(limits["low"], "Сокращение") if "low" in limits else Fraction(0)
        high = minutes(limits["high"], "Сокращение") if "high" in limits else row.wait
        if not low <= high <= row.wait:
            raise InputError(f"Этап {row.step_id}: нужны границы от 0 до {float(row.wait):g} мин в порядке возрастания.")
        options.append(Option(row.work, low, high, effort.get(row.step_id, 0)))
    return failures, options


def single_stage_threshold(candidates, process):
    """Compare the leading nominal queue package with the best other active-work measure."""
    queues = [r for r in candidates if r.wait]
    if not queues:
        return None
    queue = max(queues, key=lambda r: r.gain)
    other = max((r for r in candidates if r.step_id != queue.step_id and r.work),
                key=lambda r: r.work, default=None)
    if other is None or queue.work >= other.work or queue.gain < other.work:
        return None
    needed = other.work - queue.work
    before = next(s.get("waiting_min", 0) for s in process["steps"] if s["step_id"] == queue.step_id)
    return {"step": queue.name, "alternative": other.name, "minutes": float(needed),
            "baseline_wait": before, "percent": float(100 * needed / Fraction(str(before))) if before else None}


def plan_pilot(process, report, objective, mode, value, efforts=None, queue_risk=None):
    if objective not in ("cycle", "work") or mode not in ("limit", "target", "budget"):
        raise InputError("Выберите цель пилота и способ отбора этапов.")
    if mode == "limit":
        if type(value) is not int or not 0 <= value <= len(process["steps"]):
            raise InputError("Лимит должен быть целым числом от нуля до числа этапов.")
    elif mode == "budget":
        if type(value) is not int or not 0 <= value <= 365:
            raise InputError("Введите целый бюджет от 0 до 365 человеко-дней.")
    else:
        minutes(value, "Сокращение")

    candidates = candidates_for(process, report, objective)
    if mode == "budget":
        if not isinstance(efforts, dict) or set(efforts) != {row.step_id for row in candidates}:
            raise InputError("Введите оценку внедрения каждого этапа выбранной цели в человеко-днях.")
        if any(type(days) is not int or days < 0 for days in efforts.values()):
            raise InputError("Оценка внедрения должна быть неотрицательным целым числом человеко-дней.")
    failures, options = queue_options(candidates, queue_risk, efforts if mode == "budget" else {}, len(process["steps"]))
    chosen, adverse = solve(options, mode, value, failures)
    maximum = sum((o.work + o.high for o in options), Fraction(0))
    losses = sorted((o.high - o.low for o in options), reverse=True)
    maximum -= sum(losses[:failures])

    achieved = nominal = Fraction(0)
    stages, selected = [], []
    for i in chosen:
        row, option = candidates[i], options[i]
        waiting = option.low if i in adverse else option.high
        nominal += row.work + option.high
        achieved += row.work + waiting
        stage = {"step_id": row.step_id, "name": row.name, "work_min": float(row.work), "wait_min": float(waiting),
                 "nominal_wait_min": float(option.high), "adverse": i in adverse}
        if mode == "budget":
            stage["effort_days"] = option.days
        stages.append(stage)
        selected.extend(row.measures)
    return {"objective": objective, "mode": mode, "value": value,
            "reachable": mode != "target" or achieved >= Fraction(str(value)),
            "spent_days": sum(options[i].days for i in chosen) if mode == "budget" else None,
            "gain_min": float(achieved), "nominal_gain_min": float(nominal), "maximum_gain_min": float(maximum),
            "queue_failures": failures, "stages": stages, "selected": selected,
            "queue_bounds": [{"step_id": row.step_id, "low": float(o.low), "high": float(o.high)}
                             for row, o in zip(candidates, options) if o.low or o.high != row.wait],
            "threshold": single_stage_threshold(candidates, process) if mode == "limit" and value == 1 else None}
