"""Translate selected recommendations into one official scenario override per step."""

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
