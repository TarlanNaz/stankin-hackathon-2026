from pathlib import Path

import pytest

from app.kpi import calculate_kpi, evaluate_scenario
from app.loader import build_process, build_scenario, load_json_file
from app.models import ComparisonContext, StepOverride, ToBeScenario
from app.scenario import apply_scenario

CASE_DIR = Path(__file__).resolve().parents[1] / "alpha-bank"
EXAMPLES = CASE_DIR / "examples"
EXPECTED = load_json_file(CASE_DIR / "tests" / "expected_public_metrics.json")


def assert_metrics_close(actual: dict, expected_key: str) -> None:
    for key, expected_value in EXPECTED[expected_key].items():
        assert actual[key] == pytest.approx(expected_value, abs=0.01)


def load_process(code: str):
    return build_process(load_json_file(EXAMPLES / f"{code}.json"))


def load_p001_scenario():
    return build_scenario(load_json_file(EXAMPLES / "scenario_P001_to_be.json"))


def test_p02_p001_as_is_metrics():
    process = load_process("P001")
    metrics = calculate_kpi(process)
    assert_metrics_close(metrics.to_dict(), "P001_as_is")


def test_p03_p001_to_be_and_delta():
    process = load_process("P001")
    scenario = load_p001_scenario()
    original_snapshot = process.to_dict()

    comparison = evaluate_scenario(process, scenario)
    to_be_process = apply_scenario(process, scenario)

    assert_metrics_close(comparison.as_is.to_dict(), "P001_as_is")
    assert_metrics_close(comparison.to_be.to_dict(), "P001_to_be")
    assert_metrics_close(comparison.delta.to_dict(), "P001_delta")
    assert process.to_dict() == original_snapshot
    assert [s.step_id for s in to_be_process.steps] == [s.step_id for s in process.steps]
    assert [s.next_steps for s in to_be_process.steps] == [s.next_steps for s in process.steps]


def test_p04_volume_context_applies_to_both():
    process = load_process("P001")
    scenario = load_p001_scenario()

    base = evaluate_scenario(process, scenario)
    doubled = evaluate_scenario(process, scenario, ComparisonContext(monthly_volume=2000))

    assert doubled.is_custom_context
    assert doubled.as_is.monthly_labor_hours == pytest.approx(base.as_is.monthly_labor_hours * 2, abs=0.01)
    assert doubled.as_is.monthly_labor_cost_rub == pytest.approx(base.as_is.monthly_labor_cost_rub * 2, abs=0.01)
    assert doubled.to_be.monthly_labor_hours == pytest.approx(base.to_be.monthly_labor_hours * 2, abs=0.01)
    assert doubled.to_be.monthly_labor_cost_rub == pytest.approx(base.to_be.monthly_labor_cost_rub * 2, abs=0.01)
    assert doubled.as_is.cycle_minutes == base.as_is.cycle_minutes
    assert doubled.to_be.cycle_minutes == base.to_be.cycle_minutes


def test_p05_rate_context_applies_to_both():
    process = load_process("P001")
    scenario = load_p001_scenario()

    base = evaluate_scenario(process, scenario)
    updated = evaluate_scenario(process, scenario, ComparisonContext(hourly_cost_rub=1500))

    assert updated.is_custom_context
    assert updated.as_is.monthly_labor_cost_rub == pytest.approx(base.as_is.monthly_labor_cost_rub * 1.25, abs=0.01)
    assert updated.to_be.monthly_labor_cost_rub == pytest.approx(base.to_be.monthly_labor_cost_rub * 1.25, abs=0.01)
    assert updated.as_is.monthly_labor_hours == base.as_is.monthly_labor_hours
    assert updated.to_be.monthly_labor_hours == base.to_be.monthly_labor_hours


def test_p08_p002_as_is_metrics():
    process = load_process("P002")
    metrics = calculate_kpi(process)
    assert_metrics_close(metrics.to_dict(), "P002_as_is")


def test_p09_p003_no_change_metrics():
    process = load_process("P003")
    comparison = evaluate_scenario(process, None)
    assert_metrics_close(comparison.as_is.to_dict(), "P003_as_is")
    assert comparison.to_be == comparison.as_is
    assert comparison.delta.gross_labor_saving_rub_per_month == 0.0


def test_p12_factor_applies_to_original_snapshot():
    process = load_process("P001")
    scenario = ToBeScenario(
        scenario_id="S_FACTOR",
        process_id="P001",
        name="Factor check",
        step_overrides=(
            StepOverride(
                step_id="s2",
                technology="ocr_llm_human_review",
                rationale="Сокращение обработки документов",
                processing_factor=0.5,
                processing_assumption="Гипотеза двукратного ускорения",
                human_control="Проверка специалистом",
            ),
        ),
    )

    first = apply_scenario(process, scenario)
    second = apply_scenario(process, scenario)
    assert first.steps[1].processing_min == 9.0
    assert second.steps[1].processing_min == 9.0
    assert process.steps[1].processing_min == 18.0


def test_p16_reset_restores_as_is_and_context():
    process = load_process("P001")
    scenario = load_p001_scenario()
    original_snapshot = process.to_dict()

    changed = evaluate_scenario(
        process,
        scenario,
        ComparisonContext(monthly_volume=500, hourly_cost_rub=2000),
    )
    reset = evaluate_scenario(process, None)

    assert changed.is_custom_context
    assert not reset.is_custom_context
    assert reset.as_is == reset.to_be
    assert_metrics_close(reset.as_is.to_dict(), "P001_as_is")
    assert reset.as_is.monthly_volume == 1000
    assert reset.as_is.hourly_cost_rub == 1200.0
    assert process.to_dict() == original_snapshot

def test_web_and_typed_api_agree_on_the_full_comparison():
    from app.server import dispatch

    process = load_json_file(EXAMPLES / "P001.json")
    scenario = load_json_file(EXAMPLES / "scenario_P001_to_be.json")
    scenario["comparison_context"] = {"monthly_volume": 350, "hourly_cost_rub": 750}

    web = dispatch("/api/compare", {"process": process, "scenario": scenario})
    typed = evaluate_scenario(build_process(process), build_scenario(scenario))

    assert web["as_is"] == typed.as_is.indicators()
    assert web["to_be"] == typed.to_be.indicators()
    assert web["delta"] == typed.delta.to_dict()
    assert web["context"] == scenario["comparison_context"]
    assert web["delta"]["waiting_saved_per_case_min"] == 39
