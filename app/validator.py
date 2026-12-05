import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from app.models import ValidationErrorItem, ValidationResult

SCHEMAS_DIR = Path(__file__).resolve().parent / "schemas"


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


def validate_scenario(data: Any) -> ValidationResult:
    schema_errors = validate_scenario_schema(data)
    return ValidationResult(is_valid=len(schema_errors) == 0, errors=tuple(schema_errors))
