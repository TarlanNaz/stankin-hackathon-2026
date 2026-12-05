"""Apply a reusable pilot profile to process files and export ordinary To-Be scenarios."""

import base64
import csv
import hashlib
import io
import json
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from pilot import plan_pilot
from process_model import InputError, compare_validated, validate_source
from recommendations.recommendations import analyze_process
from scenario_adapter import scenario_from_pilot

MAX_FILES = 50
FILE_LIMIT = 2 * 1024 * 1024


def route_key(process):
    fields = ("step_id", "name", "role", "action_type", "automation_policy", "next_steps")
    route = [[step[key] for key in fields] for step in process["steps"]]
    return hashlib.sha256(json.dumps([process["process_id"], route], ensure_ascii=True).encode()).hexdigest()


def profile_from(process, params):
    risk = params.get("queue_risk") or {}
    efforts = params.get("efforts", {}) if params["mode"] == "budget" else {}
    profile = {"version": 1, "objective": params["objective"], "mode": params["mode"],
               "value": params["value"], "efforts": efforts, "queue_risk": risk}
    if efforts or risk.get("bounds"):
        profile.update(route=route_key(process), process_id=process["process_id"])
    return profile


def build_pilot(process, report, params):
    plan = plan_pilot(process, report, params.get("objective"), params.get("mode"), params.get("value"),
                      params.get("efforts"), params.get("queue_risk"))
    plan["scenario"] = scenario_from_pilot(process, report, plan)
    return plan


def validate_profile(profile):
    if not isinstance(profile, dict) or type(profile.get("version")) is not int or profile["version"] != 1:
        raise InputError("Выберите профиль пилота версии 1.")
    mode, value = profile.get("mode"), profile.get("value")
    if mode not in ("budget", "target", "limit") or profile.get("objective") not in ("cycle", "work"):
        raise InputError("Проверьте цель и ограничение профиля.")
    if type(value) not in (int, float) or not 0 <= value < float("inf"):
        raise InputError("Для профиля нужно неотрицательное конечное значение.")
    if mode != "target" and (type(value) is not int or value > (365 if mode == "budget" else 30)):
        raise InputError("Проверьте целый лимит или бюджет профиля.")
    risk, efforts = profile.get("queue_risk", {}), profile.get("efforts", {})
    if not isinstance(risk, dict) or not isinstance(efforts, dict):
        raise InputError("Проверьте оценки внедрения и риска.")
    failures, bounds = risk.get("failures", 0), risk.get("bounds", {})
    if type(failures) is not int or not 0 <= failures <= 30 or not isinstance(bounds, dict):
        raise InputError("Проверьте число очередей и границы сокращения.")
    if (efforts or bounds) and not profile.get("route"):
        raise InputError("Для оценок конкретных этапов нужен профиль исходного маршрута.")


def calculate(process, profile):
    validate_source(process)
    if profile.get("route") and profile["route"] != route_key(process):
        raise InputError("Локальные оценки относятся к другому маршруту. Откройте процесс и задайте его оценки.")
    settings = dict(profile)
    if settings["mode"] == "limit":
        settings["value"] = min(settings["value"], len(process["steps"]))
    risk = profile.get("queue_risk", {})
    settings["queue_risk"] = {**risk, "failures": min(risk.get("failures", 0), len(process["steps"]))}
    plan = build_pilot(process, analyze_process(process), settings)
    compared = compare_validated(process, plan["scenario"])
    status = "Цель выше предела" if not plan["reachable"] else "Готово" if plan["stages"] else "Без изменений"
    row = {"process_id": process["process_id"], "status": status, "count": len(plan["stages"]),
           "before": compared["as_is"]["cycle_minutes"], "after": compared["to_be"]["cycle_minutes"],
           "work_saved": compared["delta"]["active_saved_per_case_min"],
           "labor_hours": compared["delta"]["monthly_labor_hours_saved"],
           "saving_rub": compared["delta"]["gross_labor_saving_rub_per_month"]}
    return row, compared["scenario"]


def spreadsheet_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def archive(rows, scenarios):
    fields = ("filename", "process_id", "status", "count", "before", "after", "work_saved", "labor_hours",
              "saving_rub", "scenario_file", "duplicate_of", "error")
    table = io.StringIO(newline="")
    writer = csv.writer(table, delimiter=";")
    writer.writerow(("Файл", "Процесс", "Статус", "Этапов пилота", "Цикл до, мин", "Цикл после, мин",
                     "Работа сэкономлена, мин/заявку", "Труд, ч/мес", "Труд, руб/мес", "Сценарий", "Повтор строки", "Ошибка"))
    for row in rows:
        writer.writerow([spreadsheet_cell(row.get(key, "")) for key in fields])
    content = io.BytesIO()
    with ZipFile(content, "w") as out:
        out.writestr(ZipInfo("summary.csv"), table.getvalue().encode("utf-8-sig"), compress_type=ZIP_DEFLATED)
        for filename, scenario in scenarios.items():
            body = json.dumps(scenario, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
            out.writestr(ZipInfo(filename), body, compress_type=ZIP_DEFLATED)
    return base64.b64encode(content.getvalue()).decode("ascii")


def run_batch(payload, read_json):
    if not isinstance(payload, dict):
        raise InputError("Передайте профиль и исходные файлы.")
    profile, files = payload.get("profile"), payload.get("files")
    validate_profile(profile)
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_FILES:
        raise InputError(f"За один запуск можно обработать от 1 до {MAX_FILES} файлов.")
    rows, seen, scenarios = [], {}, {}
    for number, item in enumerate(files, 1):
        name = item.get("name") if isinstance(item, dict) else None
        raw = item.get("text") if isinstance(item, dict) else None
        row = {"filename": name if isinstance(name, str) and name else f"Файл {number}"}
        if isinstance(raw, str) and raw in seen:
            first = seen[raw]
            row = {**rows[first - 1], **row, "duplicate_of": first}
        else:
            try:
                if isinstance(item, dict) and item.get("issue") in ("size", "read"):
                    raise InputError("Файл превышает лимит 2 МБ." if item["issue"] == "size" else "Не удалось прочитать файл.")
                if not isinstance(raw, str):
                    raise InputError("Нужен файл процесса в формате JSON.")
                encoded = raw.encode("utf-8")
                if len(encoded) > FILE_LIMIT:
                    raise InputError("Файл превышает лимит 2 МБ.")
                result, scenario = calculate(read_json(encoded), profile)
                filename = f"scenarios/{number:03d}.json"
                scenarios[filename] = scenario
                row.update(result, scenario_file=filename)
            except (InputError, RecursionError, UnicodeError, OverflowError) as error:
                message = str(error) if isinstance(error, InputError) else "Проверьте кодировку и размер значений JSON."
                row.update(status="Ошибка", error=message)
            if isinstance(raw, str):
                seen[raw] = number
        rows.append(row)
    return {"rows": rows, "scenario_count": len(scenarios), "archive": archive(rows, scenarios)}
