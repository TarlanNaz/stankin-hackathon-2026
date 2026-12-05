import json
from pathlib import Path
from typing import Any, Union

from app.models import (
    ComparisonContext,
    Process,
    Step,
    StepOverride,
    ToBeScenario,
    ValidationErrorItem,
)


class JsonLoadError(Exception):
    def __init__(self, error: ValidationErrorItem):
        self.error = error
        super().__init__(error.message)


def parse_json_text(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise JsonLoadError(
            ValidationErrorItem(
                field="json",
                message=f"Некорректный JSON (строка {exc.lineno}, столбец {exc.colno}): {exc.msg}",
                code="invalid_json",
            )
        ) from exc


def load_json_file(path: Union[str, Path]) -> Any:
    file_path = Path(path)
    try:
        content = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise JsonLoadError(
            ValidationErrorItem(
                field="file",
                message=f"Не удалось прочитать файл {file_path}: {exc}",
                code="file_read_error",
            )
        ) from exc
    return parse_json_text(content)


def build_process(data: dict) -> Process:
    steps = tuple(
        Step(
            step_id=item["step_id"],
            name=item["name"],
            role=item["role"],
            action_type=item["action_type"],
            processing_min=float(item["processing_min"]),
            waiting_min=float(item["waiting_min"]),
            automation_policy=item["automation_policy"],
            next_steps=tuple(item["next_steps"]),
            error_rate=float(item["error_rate"]) if "error_rate" in item else None,
            description=item.get("description"),
        )
        for item in data["steps"]
    )
    return Process(
        process_id=data["process_id"],
        name=data["name"],
        monthly_volume=int(data["monthly_volume"]),
        hourly_cost_rub=float(data["hourly_cost_rub"]),
        steps=steps,
        description=data.get("description"),
    )


def build_scenario(data: dict) -> ToBeScenario:
    context_data = data.get("comparison_context")
    comparison_context = None
    if context_data is not None:
        comparison_context = ComparisonContext(
            monthly_volume=int(context_data["monthly_volume"])
            if "monthly_volume" in context_data
            else None,
            hourly_cost_rub=float(context_data["hourly_cost_rub"])
            if "hourly_cost_rub" in context_data
            else None,
        )

    overrides = tuple(
        StepOverride(
            step_id=item["step_id"],
            technology=item["technology"],
            rationale=item["rationale"],
            processing_min=float(item["processing_min"])
            if "processing_min" in item
            else None,
            processing_factor=float(item["processing_factor"])
            if "processing_factor" in item
            else None,
            waiting_min=float(item["waiting_min"]) if "waiting_min" in item else None,
            waiting_factor=float(item["waiting_factor"])
            if "waiting_factor" in item
            else None,
            processing_assumption=item.get("processing_assumption"),
            waiting_assumption=item.get("waiting_assumption"),
            human_control=item.get("human_control"),
        )
        for item in data["step_overrides"]
    )
    return ToBeScenario(
        scenario_id=data["scenario_id"],
        process_id=data["process_id"],
        name=data["name"],
        step_overrides=overrides,
        note=data.get("note"),
        comparison_context=comparison_context,
    )
