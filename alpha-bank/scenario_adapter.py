"""Translate selected recommendations into one official scenario override per step."""

from fractions import Fraction

from process_model import InputError, empty_scenario

TECHNOLOGIES = {"rules": "rules_api", "api": "rules_api", "rpa": "rpa", "ml": "classic_ml",
                "genai": "ocr_llm_human_review", "report_template": "template_automation", "manual": "manual"}


def scenario_from_selection(process, report, selected):
    if not isinstance(selected, list):
        raise InputError("selected: передайте список выбранных рекомендаций.")
    requested = set()
    for item in selected:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("step_id", "technology")):
            raise InputError("Для рекомендации нужны step_id и technology.")
        requested.add((item["step_id"], item["technology"]))

    scenario = empty_scenario(process)
    scenario["name"] = "Выбранные рекомендации"
    findings = {finding["step_id"]: finding for finding in report["findings"]}
    for step in process["steps"]:
        sid = step["step_id"]
        if sid not in findings:
            continue
        finding = findings[sid]
        measures = []
        for measure in finding["measures"]:
            key = (sid, measure["technology"])
            if key in requested:
                measures.append(measure)
                requested.remove(key)
        if not measures:
            continue
        edit = {"step_id": sid, "technology": "manual" if step["automation_policy"] == "manual_only" else "none",
                "rationale": " ".join(m["action"] + " " + m["rationale"] for m in measures)}
        for measure in measures:
            tech = measure["technology"]
            if tech != "workflow":
                edit["technology"] = TECHNOLOGIES[tech]
                if finding["execution_mode"] == "human_review" and tech != "manual":
                    edit["human_control"] = (
                        f"{step['role']} сверяет подготовленный результат с источником и подтверждает его до передачи дальше."
                    )
            hypothesis = measure["hypothesis"]
            if hypothesis:
                field = hypothesis["field"]
                edit[field] = hypothesis["after_min"]
                edit[field.replace("_min", "_assumption")] = hypothesis["assumption"]
        scenario["step_overrides"].append(edit)
    if requested:
        raise InputError("Выбранная рекомендация отсутствует в анализе этого процесса.")
    return scenario


def scenario_from_pilot(process, report, plan):
    scenario = scenario_from_selection(process, report, plan["selected"])
    scenario["scenario_id"] = "pilot"
    scenario["name"] = "Пилот с учётом риска" if plan["queue_failures"] else "План пилота"
    scope = {"limit": "Лимит этапов", "target": "Целевое сокращение в минутах", "budget": "Бюджет в человеко-днях"}
    metric = "цикла" if plan["objective"] == "cycle" else "работы"
    scenario["note"] = (f"{scope[plan['mode']]} — {plan['value']}. До {plan['queue_failures']} очередей могут "
                        f"дать нижнюю оценку. Расчётное сокращение {metric} — {plan['gain_min']:g} мин на заявку "
                        f"при принятой гипотезе о работе.")
    if plan["queue_bounds"]:
        bounds = ", ".join(f"{r['step_id']} — {r['low']:g}–{r['high']:g}" for r in plan["queue_bounds"])
        scenario["note"] += f" Принятые границы сокращения очереди в минутах на заявку: {bounds}."
    originals = {s["step_id"]: s for s in process["steps"]}
    stages = {s["step_id"]: s for s in plan["stages"]}
    for edit in scenario["step_overrides"]:
        if "waiting_min" not in edit:
            continue
        sid = edit["step_id"]
        stage = stages[sid]
        original = Fraction(str(originals[sid]["waiting_min"]))
        saved = Fraction(str(stage["wait_min"]))
        nominal = stage["nominal_wait_min"]
        if original - Fraction(str(edit["waiting_min"])) != saved:
            edit["waiting_min"] = float(max(0, original - saved))
        edit["waiting_assumption"] += (f" Плановый выигрыш от очереди — {nominal:g} мин. "
                                       f"В этом варианте учтено {stage['wait_min']:g} мин.")
    return scenario
