import copy
from pathlib import Path

import pytest

from app.loader import JsonLoadError, build_process, load_json_file, parse_json_text
from app.validator import validate_process, validate_scenario

EXAMPLES = Path(__file__).resolve().parents[1] / "alpha-bank" / "examples"


def load_p001_dict() -> dict:
    return load_json_file(EXAMPLES / "P001.json")


def load_p001_scenario_dict() -> dict:
    return load_json_file(EXAMPLES / "scenario_P001_to_be.json")


def test_p01_import_and_graph():
    raw = load_p001_dict()
    result = validate_process(raw)
    assert result.is_valid
    process = build_process(raw)
    assert len(process.steps) == 6
    links_count = sum(len(step.next_steps) for step in process.steps)
    assert links_count == 5


def test_invalid_json_syntax():
    with pytest.raises(JsonLoadError) as exc_info:
        parse_json_text("{broken json")
    assert exc_info.value.error.code == "invalid_json"


def test_p06_negative_processing_time():
    raw = load_p001_dict()
    raw["steps"][0]["processing_min"] = -1
    result = validate_process(raw)
    assert not result.is_valid
    assert result.errors[0].field == "steps[0].processing_min"


def test_p07_unknown_next_step():
    raw = load_p001_dict()
    raw["steps"][0]["next_steps"] = ["missing_step"]
    result = validate_process(raw)
    assert not result.is_valid
    codes = {error.code for error in result.errors}
    assert "unknown_next_step" in codes


def test_p10_manual_only_restrictions():
    process = build_process(load_p001_dict())

    bad_tech = load_p001_scenario_dict()
    bad_tech["step_overrides"][4]["technology"] = "rpa"
    res_tech = validate_scenario(bad_tech, process)
    assert not res_tech.is_valid
    assert any(err.code == "manual_only_technology" for err in res_tech.errors)

    bad_time = load_p001_scenario_dict()
    bad_time["step_overrides"][4]["processing_min"] = 5
    res_time = validate_scenario(bad_time, process)
    assert not res_time.is_valid
    assert any(err.code == "manual_only_processing_reduction" for err in res_time.errors)

    valid_waiting = load_p001_scenario_dict()
    assert validate_scenario(valid_waiting, process).is_valid


def test_p11_direct_value_and_factor_conflict():
    process = build_process(load_p001_dict())

    conflict_proc = load_p001_scenario_dict()
    conflict_proc["step_overrides"][0]["processing_factor"] = 0.5
    assert not validate_scenario(conflict_proc, process).is_valid

    conflict_wait = load_p001_scenario_dict()
    conflict_wait["step_overrides"][0]["waiting_factor"] = 0.5
    assert not validate_scenario(conflict_wait, process).is_valid


def test_p13_unknown_duplicate_and_foreign_ids():
    process = build_process(load_p001_dict())

    foreign = load_p001_scenario_dict()
    foreign["process_id"] = "P002"
    res_foreign = validate_scenario(foreign, process)
    assert any(err.code == "process_id_mismatch" for err in res_foreign.errors)

    unknown = load_p001_scenario_dict()
    unknown["step_overrides"][0]["step_id"] = "s999"
    res_unknown = validate_scenario(unknown, process)
    assert any(err.code == "unknown_step_id" for err in res_unknown.errors)

    duplicate = load_p001_scenario_dict()
    duplicate["step_overrides"].append(copy.deepcopy(duplicate["step_overrides"][0]))
    res_dup = validate_scenario(duplicate, process)
    assert any(err.code == "duplicate_override_step_id" for err in res_dup.errors)


def test_p14_human_review_requires_human_control():
    process = build_process(load_p001_dict())
    scenario = load_p001_scenario_dict()
    del scenario["step_overrides"][1]["human_control"]
    result = validate_scenario(scenario, process)
    assert not result.is_valid
    assert any(err.code == "missing_human_control" for err in result.errors)


def test_p15_waiting_change_requires_assumption():
    process = build_process(load_p001_dict())
    scenario = load_p001_scenario_dict()
    del scenario["step_overrides"][0]["waiting_assumption"]
    result = validate_scenario(scenario, process)
    assert not result.is_valid
    assert any(err.code == "schema_required" for err in result.errors)
