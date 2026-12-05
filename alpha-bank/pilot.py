"""Choose stages for a pilot under the additive hypotheses of the linear process model."""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite

from process_model import InputError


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


def within_budget(candidates, budget, efforts):
    if not isinstance(efforts, dict) or set(efforts) != {row.step_id for row in candidates}:
        raise InputError("Введите оценку внедрения каждого этапа выбранной цели в человеко-днях.")
    if any(type(days) is not int or days < 0 for days in efforts.values()):
        raise InputError("Оценка внедрения должна быть неотрицательным целым числом человеко-дней.")
    # Each entry represents an exact spend. Descending updates use each stage at most once.
    states = [None] * (budget + 1)
    states[0] = (Fraction(0), Fraction(0), 0)
    for i, row in enumerate(candidates):
        cost = efforts[row.step_id]
        bit = 1 << (len(candidates) - 1 - i)
        for spend in range(budget, cost - 1, -1):
            previous = states[spend - cost]
            if previous is None:
                continue
            gain, work, mask = previous
            option = (gain + row.gain, work + row.work, mask | bit)
            if states[spend] is None or option > states[spend]:
                states[spend] = option
    # Prefer the cheaper plan after a tie on both benefit and labour.
    _, _, negative_spend, mask = max((state[0], state[1], -spend, state[2])
                                     for spend, state in enumerate(states) if state is not None)
    chosen = [row for i, row in enumerate(candidates) if mask & (1 << (len(candidates) - 1 - i))]
    return chosen, -negative_spend


def plan_pilot(process, report, objective, mode, value, efforts=None):
    if objective not in ("cycle", "work") or mode not in ("limit", "target", "budget"):
        raise InputError("Выберите цель пилота и способ отбора этапов.")
    if mode == "limit":
        if type(value) is not int or not 0 <= value <= len(process["steps"]):
            raise InputError("Лимит должен быть целым числом от нуля до числа этапов.")
    elif mode == "budget":
        if type(value) is not int or not 0 <= value <= 365:
            raise InputError("Введите целый бюджет от 0 до 365 человеко-дней.")
    elif type(value) not in (int, float) or not isfinite(value) or value < 0:
        raise InputError("Введите конечное неотрицательное сокращение в минутах.")

    candidates = candidates_for(process, report, objective)
    maximum = sum((row.gain for row in candidates), Fraction(0))
    spent = None
    if mode == "budget":
        chosen, spent = within_budget(candidates, value, efforts)
    elif mode == "limit":
        chosen = candidates[:value]
    else:
        chosen = []
        total = Fraction(0)
        target = Fraction(str(value))
        for row in candidates:
            if total >= target:
                break
            chosen.append(row)
            total += row.gain

    achieved = sum((row.gain for row in chosen), Fraction(0))
    stages, selected = [], []
    for row in chosen:
        stage = {"step_id": row.step_id, "name": row.name, "work_min": float(row.work), "wait_min": float(row.wait)}
        if mode == "budget":
            stage["effort_days"] = efforts[row.step_id]
        stages.append(stage)
        selected.extend(row.measures)
    return {"objective": objective, "mode": mode, "value": value,
            "reachable": mode != "target" or achieved >= Fraction(str(value)), "spent_days": spent,
            "gain_min": float(achieved), "maximum_gain_min": float(maximum), "stages": stages, "selected": selected}
