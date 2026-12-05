import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from app.models import ValidationErrorItem, ValidationResult

SCHEMAS_DIR = Path(__file__).resolve().parent / "schemas"


def load_schema(filename: str) -> dict:
    schema_path = SCHEMAS_DIR / filename
    return json.loads(schema_path.read_text(encoding="utf-8"))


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
    return ValidationErrorItem(
        field=field_path,
        message=error.message,
        code=f"schema_{error.validator}",
    )


def validate_process_schema(data: Any) -> list[ValidationErrorItem]:
    schema = load_schema("process.schema.json")
    validator = Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(data), key=lambda err: list(err.absolute_path))
    return [format_schema_error(err) for err in errors]


def validate_process(data: Any) -> ValidationResult:
    errors = validate_process_schema(data)
    return ValidationResult(is_valid=len(errors) == 0, errors=tuple(errors))
