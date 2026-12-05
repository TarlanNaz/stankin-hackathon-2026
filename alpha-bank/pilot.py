"""Choose stages for a pilot under the additive hypotheses of the linear process model."""

from fractions import Fraction
from math import isfinite

from process_model import InputError


def plan_pilot(process, report, objective, mode, value):
    if objective not in ("cycle", "work") or mode not in ("limit", "target"):
        raise InputError("Выберите цель пилота и способ отбора этапов.")
    if mode == "limit":
        if type(value) is not int or not 0 <= value <= len(process["steps"]):
            raise InputError("Лимит должен быть целым числом от нуля до числа этапов.")
    elif type(value) not in (int, float) or not isfinite(value) or value < 0:
        raise InputError("Введите конечное неотрицательное сокращение в минутах.")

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
            candidates.append((work + wait, work, sid, step["name"], measures))

    # Stable ties retain the route order. Equal cycle gains favour the larger labour saving.
    candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
    maximum = sum((row[0] for row in candidates), Fraction(0))
    target = Fraction(str(value))
    achieved = Fraction(0)
    stages = []
    selected = []
    for gain, work, sid, name, measures in candidates:
        if (mode == "limit" and len(stages) == value) or (mode == "target" and achieved >= target):
            break
        achieved += gain
        stages.append({"step_id": sid, "name": name, "work_min": float(work), "wait_min": float(gain - work)})
        selected.extend(measures)
    return {"objective": objective, "mode": mode, "value": value, "reachable": mode == "limit" or achieved >= target,
            "gain_min": float(achieved), "maximum_gain_min": float(maximum), "stages": stages, "selected": selected}
