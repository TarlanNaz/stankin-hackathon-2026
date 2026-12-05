"""Deterministic analysis of a validated linear AI Process Architect process."""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Thresholds:
    processing_min: float = 10
    processing_share: float = 0.15
    waiting_min: float = 15
    waiting_share: float = 0.20

    def __post_init__(self) -> None:
        for minutes in (self.processing_min, self.waiting_min):
            if not math.isfinite(minutes) or minutes < 0:
                raise ValueError("Порог времени должен быть конечным и неотрицательным.")
        for share in (self.processing_share, self.waiting_share):
            if not 0 <= share <= 1:
                raise ValueError("Порог доли должен быть от 0 до 1.")


@dataclass(frozen=True)
class Approach:
    technology: str
    action: str
    rationale: str
    risk: str
    pilot_check: str
    reduction: float
    requires_human_review: bool = False


RULES = Approach(
    "rules",
    "Вынести формальные проверки и преобразования в явные правила.",
    "Для структурированных полей критерии можно задать схемой, списком условий или шаблоном.",
    "Изменения форматов могут давать ложные отказы или пропуски.",
    "Подтвердить формализуемость критериев и прогнать типовые случаи и исключения.",
    0.35,
)
API = Approach(
    "api",
    "Передавать, получать или обновлять структурированные данные через API.",
    "При наличии подходящего API можно убрать повторный ввод и ручную передачу данных.",
    "Сбой интеграции или повторный запрос могут задержать обработку или создать дубликат.",
    "Проверить наличие API, права доступа, обработку сбоев и защиту от повторной записи.",
    0.40,
)
RPA = Approach(
    "rpa",
    "Автоматизировать повторяющиеся действия в стабильном интерфейсе.",
    "Сценарий работы в интерфейсе подходит для RPA, если нужной операции нет в API.",
    "Изменение интерфейса может сломать сценарий.",
    "Подтвердить отсутствие подходящего API и проверить обработку исключений.",
    0.30,
)
GENAI = Approach(
    "genai",
    "Подготовить черновик или извлечь сведения из неструктурированного текста со ссылками на фрагменты источника.",
    "При переменной структуре и формулировках задача требует работы со смыслом текста.",
    "Модель может пропустить или выдумать сведения. Сотрудник сверяет результат с источником.",
    "Проверить, хватает ли шаблонов или OCR с правилами. Сравнить точность и время проверки на размеченных документах.",
    0.25,
    True,
)
REPORT_TEMPLATE = Approach(
    "report_template",
    "Подставить сверенные показатели и отклонения в повторяющиеся поля отчёта.",
    "Если структура отчёта стабильна, шаблон убирает повторный перенос цифр. Аналитик объясняет их причины.",
    "Смена периода, единиц или формулы может дать правдоподобное неверное число.",
    "На нескольких отчётах сверить каждую подстановку с источником и замерить подготовку вместе с проверкой.",
    0.15,
    True,
)
ML = Approach(
    "ml",
    "Проверить модель классификации или скоринга на исторических размеченных примерах.",
    "Для повторяемой задачи прогнозирования пригодна модель, обученная на структурированных признаках.",
    "Смещение выборки и изменение данных могут ухудшить прогнозы. Сотрудник проверяет результат.",
    "Подтвердить наличие репрезентативной разметки и сравнить качество с простым базовым правилом.",
    0.20,
    True,
)

APPROACH_BY_ACTION = {
    "reporting": REPORT_TEMPLATE,
    **dict.fromkeys(("validation", "verification", "validate", "rule_check", "structured_validation",
                     "data_validation", "calculation", "calculate", "template", "notification", "notify",
                     "проверка_данных", "расчёт", "расчет", "уведомление"), RULES),
    **dict.fromkeys(("data_entry", "registration", "register", "data_transfer", "data_lookup",
                     "data_retrieval", "integration", "api", "регистрация", "ввод_данных"), API),
    **dict.fromkeys(("rpa", "ui_entry", "ui_automation", "legacy_ui", "legacy_data_entry"), RPA),
    **dict.fromkeys(("document_extraction", "document_processing", "document_analysis", "text_analysis",
                     "text_generation", "unstructured_text", "summarization", "извлечение_из_документов",
                     "анализ_текста"), GENAI),
    **dict.fromkeys(("classification", "prediction", "forecasting", "scoring", "risk_scoring",
                     "anomaly_detection", "классификация", "прогнозирование", "скоринг"), ML),
}

DECISION_ACTIONS = {
    "approval", "approve", "decision", "decision_making", "final_decision", "risk_assessment",
    "signing", "signature", "согласование", "решение", "оценка_рисков", "подписание",
}


def _action_key(action_type: str) -> str:
    return "_".join(action_type.casefold().replace("-", " ").replace("_", " ").split())


def _signal(minutes: float, total: float, min_minutes: float, min_share: float, kind: str) -> dict | None:
    if not minutes or minutes < min_minutes:
        return None
    share = minutes / total
    # A decimal share at the threshold can round a few float steps below it.
    if share < min_share and not math.isclose(share, min_share, rel_tol=1e-15):
        return None
    label = "активной работы" if kind == "processing" else "ожидания"
    threshold_percent = Decimal(str(min_share)).scaleb(2).normalize()
    return {
        "kind": kind,
        "minutes": minutes,
        "share": share,
        "explanation": (
            f"{minutes:g} мин из {total:g} мин {label} процесса ({share * 100:.6g}%). "
            f"Порог отбора — {min_minutes:g} мин и {threshold_percent:f}% {label}."
        ),
    }


def _measure(technology: str, action: str, rationale: str, risk: str, pilot_check: str,
             field: str, before: float, reduction: float, assumption: str = "") -> dict:
    return {
        "technology": technology,
        "action": action,
        "rationale": rationale,
        "risk": risk,
        "pilot_check": pilot_check,
        "hypothesis": {
            "status": "hypothesis",
            "field": field,
            "before_min": before,
            "after_min": float(Fraction(str(before)) * (1 - Fraction(str(reduction)))),
            "reduction_fraction": reduction,
            "assumption": assumption,
        } if reduction else None,
    }


def _processing_measure(step: Mapping[str, Any], approach: Approach | None, protected: bool) -> dict:
    policy = step["automation_policy"]
    before = step["processing_min"]
    if policy == "manual_only" or protected or approach is None:
        action = "Сохранить ручное действие и изучить причины трудозатрат."
        if policy == "manual_only":
            rationale = "Политика manual_only закрепляет выполнение операции за сотрудником."
        elif protected:
            rationale = "Тип операции указывает на решение или согласование, за которое отвечает сотрудник."
        else:
            action = "Сохранить текущий способ выполнения и изучить причины трудозатрат."
            rationale = "Тип операции не даёт достаточных сведений для обоснованного выбора технологии."
        return _measure(
            "manual", action,
            rationale,
            "Автоматизация необследованной операции может пропустить исключения или убрать обязательный контроль.",
            "Разобрать на выборке, сколько времени уходит на подготовку, само действие и повторную работу.",
            "processing_min", before, 0,
        )

    action = approach.action
    reduction = approach.reduction
    assumption = "Пилот подтвердит, что технология убирает указанную долю активной работы с учётом исключений."
    if policy == "human_review" or approach.requires_human_review:
        action += " Ограничить автоматизацию подготовкой черновика. Проверку и итоговое действие выполняет сотрудник."
        reduction = min(reduction, 0.15)
        assumption = "Сокращается подготовка. В новом времени учтены проверка и итоговое действие сотрудника."
    return _measure(
        approach.technology, action, approach.rationale, approach.risk, approach.pilot_check,
        "processing_min", before, reduction, assumption,
    )


def _queue_measure(before: float) -> dict:
    return _measure(
        "workflow",
        "Проверить очередь и время до взятия заявки в работу. Если задержка возникает в очереди, "
        "настроить приоритеты, ответственного и эскалацию по SLA.",
        "По агрегированному ожиданию видна задержка, но её причина требует проверки на событиях процесса.",
        "Ожидание может зависеть от внешнего участника или обязательной паузы. Срочные заявки могут вытеснить обычные.",
        "Разделить внешние паузы и управляемую очередь по меткам времени. Сравнить ожидание и просрочки на пилоте.",
        "waiting_min", before, 0.20,
        "Ожидание можно сократить на указанную долю, если события подтвердят достаточный размер управляемой очереди.",
    )


def analyze_process(process: Mapping[str, Any], *, thresholds: Thresholds = Thresholds()) -> dict:
    """Return JSON-ready findings and proposed step edits. Call after schema/graph validation."""
    steps = process["steps"]
    active_total = sum(step["processing_min"] for step in steps)
    waiting_total = sum(step["waiting_min"] for step in steps)
    ranked_findings = []

    for step in steps:
        processing = _signal(step["processing_min"], active_total,
                             thresholds.processing_min, thresholds.processing_share, "processing")
        waiting = _signal(step["waiting_min"], waiting_total,
                          thresholds.waiting_min, thresholds.waiting_share, "waiting")
        if processing is None and waiting is None:
            continue

        action_key = _action_key(step["action_type"])
        approach = APPROACH_BY_ACTION.get(action_key)
        protected = action_key in DECISION_ACTIONS
        policy = step["automation_policy"]
        if policy == "manual_only":
            execution_mode = "manual"
            constraint = "Операцию выполняет сотрудник. Допустимы только организационные изменения очереди."
        elif protected:
            execution_mode = "manual"
            constraint = "Решение или согласование выполняет сотрудник вручную. Исходные требования к проверке сохраняются."
        elif processing and approach and (policy == "human_review" or approach.requires_human_review):
            execution_mode = "human_review"
            constraint = "Сотрудник проверяет черновик и выполняет итоговое действие."
        elif policy == "human_review":
            execution_mode = "human_review"
            constraint = "Сохранить действующую проверку сотрудником и текущий способ выполнения операции."
        elif processing and approach:
            execution_mode = "automation_allowed"
            constraint = "Автоматизация допустима после проверки условий на пилоте."
        else:
            execution_mode = "unchanged"
            constraint = "Сохранить текущий способ выполнения операции."

        measures = []
        if processing:
            measures.append(_processing_measure(step, approach, protected))
        if waiting:
            measures.append(_queue_measure(step["waiting_min"]))

        signals = [signal for signal in (processing, waiting) if signal is not None]
        # Sum the decimal input values exactly so equivalent totals sort as ties.
        priority = sum(Fraction(str(signal["minutes"])) for signal in signals)
        finding = {
            "step_id": step["step_id"],
            "step_name": step["name"],
            "action_type": step["action_type"],
            "reported_error_rate": step.get("error_rate"),
            "automation_policy": policy,
            "execution_mode": execution_mode,
            "constraint": constraint,
            "priority_minutes": int(priority) if priority.denominator == 1 else float(priority),
            "signals": signals,
            "measures": measures,
        }
        ranked_findings.append((priority, finding))

    ranked_findings.sort(key=lambda entry: entry[0], reverse=True)
    findings = [finding for _, finding in ranked_findings]
    if findings:
        summary = f"Этапов с существенной нагрузкой или ожиданием: {len(findings)}."
        if any(measure["hypothesis"] is not None for finding in findings for measure in finding["measures"]):
            summary += " Предложенные значения времени — гипотезы для отдельной проверки на пилоте."
        else:
            summary += " Рекомендации описывают, что проверить. Числовых изменений времени пока нет."
    else:
        summary = (
            "По заданным порогам существенных трудозатрат и задержек не обнаружено. "
            "Рекомендуется сохранить текущий процесс."
        )
    return {
        "process_id": process["process_id"],
        "method": "deterministic_rules",
        "thresholds": asdict(thresholds),
        "status": "findings" if findings else "no_change",
        "summary": summary,
        "findings": findings,
    }


def main(
    analyzer: Callable[[Mapping[str, Any]], dict] = analyze_process,
    *,
    description: str = "Анализ валидированного JSON бизнес-процесса",
) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("process", type=Path, help="JSON-файл процесса в UTF-8")
    args = parser.parse_args()
    try:
        process = json.loads(args.process.read_text(encoding="utf-8-sig"))
        # A shell may decode redirected stdout using a different code page.
        output = json.dumps(analyzer(process), ensure_ascii=not sys.stdout.isatty(), indent=2, allow_nan=False)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(f"Не удалось проанализировать процесс: {error}", file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
