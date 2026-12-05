import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from app.models import Process, ValidationErrorItem, ValidationResult

SCHEMAS_DIR = Path(__file__).resolve().parent / "schemas"
MANUAL_TECHNOLOGIES = {"manual", "none"}


def load_schema(filename: str) -> dict:
    schema_path = SCHEMAS_DIR / filename
    return json.loads(schema_path.read_text(encoding="utf-8"))


@lru_cache(maxsize=2)
def compiled_schema(filename: str) -> Draft202012Validator:
    return Draft202012Validator(load_schema(filename))


def format_path(path_parts: Any) -> str:
    parts = list(path_parts)
    if not parts:
        return "root"
    result = ""
    for part in parts:
        if isinstance(part, int):
            result += f"[{part}]"
        elif result:
            result += f".{part}"
        else:
            result = str(part)
    return result


def format_schema_error(error: Any) -> ValidationErrorItem:
    field_path = format_path(error.absolute_path)
    validator_name = error.validator
    rule = error.validator_value

    if validator_name == "not" and isinstance(rule, dict) and "required" in rule:
        fields = rule["required"]
        message = f"Выберите один способ задания времени: {fields[0]} или {fields[1]}"
    elif validator_name == "required" and isinstance(error.instance, dict):
        missing = [field for field in rule if field not in error.instance]
        message = "Не заполнены обязательные поля: " + ", ".join(missing)
    elif validator_name == "additionalProperties" and isinstance(error.instance, dict):
        allowed = set(error.schema.get("properties", {}).keys())
        extra = sorted(set(error.instance.keys()) - allowed)
        message = "Недопустимые лишние поля: " + ", ".join(extra)
    elif validator_name == "enum":
        message = "Допустимые значения: " + ", ".join(map(str, rule))
    elif validator_name == "minimum":
        message = f"Значение должно быть не меньше {rule}"
    elif validator_name == "maximum":
        message = f"Значение должно быть не больше {rule}"
    elif validator_name == "minLength":
        message = "Строка не может быть пустой"
    elif validator_name == "minItems":
        message = f"Нужно элементов не меньше {rule}"
    elif validator_name == "maxItems":
        message = f"Допускается элементов не больше {rule}"
    elif validator_name == "uniqueItems":
        message = "Значения должны быть уникальными"
    elif validator_name == "type":
        message = f"Ожидается тип {rule}"
    else:
        message = error.message

    return ValidationErrorItem(
        field=field_path,
        message=message,
        code=f"schema_{validator_name}",
    )


def validate_process_schema(data: Any) -> list[ValidationErrorItem]:
    validator = compiled_schema("process.schema.json")
    errors = sorted(validator.iter_errors(data), key=lambda err: list(err.absolute_path))
    return [format_schema_error(err) for err in errors]


def validate_process_logic(data: dict) -> list[ValidationErrorItem]:
    errors: list[ValidationErrorItem] = []
    steps = data.get("steps", [])
    seen_ids: set[str] = set()
    all_ids: set[str] = set()

    for index, step in enumerate(steps):
        step_id = step["step_id"]
        if step_id in seen_ids:
            errors.append(
                ValidationErrorItem(
                    field=f"steps[{index}].step_id",
                    message=f"Дублирующийся step_id: {step_id}",
                    code="duplicate_step_id",
                )
            )
        seen_ids.add(step_id)
        all_ids.add(step_id)

    last_index = len(steps) - 1
    for index, step in enumerate(steps):
        step_id = step["step_id"]
        next_steps = step["next_steps"]

        for link_index, target_id in enumerate(next_steps):
            if target_id not in all_ids:
                errors.append(
                    ValidationErrorItem(
                        field=f"steps[{index}].next_steps[{link_index}]",
                        message=f"Шаг {step_id} ссылается на несуществующий step_id: {target_id}",
                        code="unknown_next_step",
                    )
                )

        if index == last_index:
            if len(next_steps) != 0:
                errors.append(
                    ValidationErrorItem(
                        field=f"steps[{index}].next_steps",
                        message=f"Последний шаг {step_id} не должен иметь next_steps",
                        code="invalid_last_step_links",
                    )
                )
        else:
            expected_next = steps[index + 1]["step_id"]
            if len(next_steps) != 1 or next_steps[0] != expected_next:
                errors.append(
                    ValidationErrorItem(
                        field=f"steps[{index}].next_steps",
                        message=f"Связи должны следовать порядку этапов. После {step_id} ожидается {expected_next}",
                        code="non_linear_next_steps",
                    )
                )

    return errors


def validate_process(data: Any) -> ValidationResult:
    schema_errors = validate_process_schema(data)
    if schema_errors:
        return ValidationResult(is_valid=False, errors=tuple(schema_errors))
    logic_errors = validate_process_logic(data)
    return ValidationResult(is_valid=len(logic_errors) == 0, errors=tuple(logic_errors))


def validate_scenario_schema(data: Any) -> list[ValidationErrorItem]:
    validator = compiled_schema("to_be.schema.json")
    errors = sorted(validator.iter_errors(data), key=lambda err: list(err.absolute_path))
    return [format_schema_error(err) for err in errors]


def validate_scenario_logic(data: dict, process: Process) -> list[ValidationErrorItem]:
    errors: list[ValidationErrorItem] = []

    if data["process_id"] != process.process_id:
        errors.append(
            ValidationErrorItem(
                field="process_id",
                message=f"Сценарий относится к процессу {data['process_id']}, а загружен {process.process_id}",
                code="process_id_mismatch",
            )
        )

    steps_by_id = {step.step_id: step for step in process.steps}
    seen_ids: set[str] = set()

    for index, override in enumerate(data["step_overrides"]):
        prefix = f"step_overrides[{index}]"
        step_id = override["step_id"]

        if step_id not in steps_by_id:
            errors.append(
                ValidationErrorItem(
                    field=f"{prefix}.step_id",
                    message=f"Неизвестный step_id в сценарии: {step_id}",
                    code="unknown_step_id",
                )
            )
            continue

        if step_id in seen_ids:
            errors.append(
                ValidationErrorItem(
                    field=f"{prefix}.step_id",
                    message=f"Этап {step_id} указан в сценарии повторно",
                    code="duplicate_override_step_id",
                )
            )
            continue
        seen_ids.add(step_id)

        for text_field in ("rationale", "processing_assumption", "waiting_assumption"):
            if text_field in override and not override[text_field].strip():
                errors.append(
                    ValidationErrorItem(
                        field=f"{prefix}.{text_field}",
                        message=f"Поле {text_field} не может состоять только из пробелов",
                        code="blank_text_field",
                    )
                )

        step = steps_by_id[step_id]
        policy = step.automation_policy
        technology = override["technology"]

        if policy == "manual_only":
            if technology not in MANUAL_TECHNOLOGIES:
                errors.append(
                    ValidationErrorItem(
                        field=f"{prefix}.technology",
                        message=f"Этап {step_id} имеет ограничение manual_only, допустимы только manual или none",
                        code="manual_only_technology",
                    )
                )

            if "processing_min" in override:
                new_processing = float(override["processing_min"])
            elif "processing_factor" in override:
                new_processing = step.processing_min * float(override["processing_factor"])
            else:
                new_processing = step.processing_min

            if new_processing < step.processing_min:
                errors.append(
                    ValidationErrorItem(
                        field=f"{prefix}.processing_min",
                        message=f"Для manual_only этапа {step_id} нельзя сокращать активное время за счёт автоматизации",
                        code="manual_only_processing_reduction",
                    )
                )

        needs_human_control = (
            policy == "human_review" and technology not in MANUAL_TECHNOLOGIES
        ) or technology == "ocr_llm_human_review"

        if needs_human_control and not override.get("human_control", "").strip():
            errors.append(
                ValidationErrorItem(
                    field=f"{prefix}.human_control",
                    message=f"Для этапа {step_id} необходимо указать human_control",
                    code="missing_human_control",
                )
            )

    return errors


def validate_scenario(data: Any, process: Process | None = None) -> ValidationResult:
    schema_errors = validate_scenario_schema(data)
    if schema_errors:
        return ValidationResult(is_valid=False, errors=tuple(schema_errors))
    if process is None:
        return ValidationResult(is_valid=True)
    logic_errors = validate_scenario_logic(data, process)
    return ValidationResult(is_valid=len(logic_errors) == 0, errors=tuple(logic_errors))
