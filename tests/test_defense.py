from io import BytesIO

import pytest
from pptx import Presentation

from app.defense import SLIDE_NAME, TEMPLATE
from app.server import EXAMPLE_PROCESSES, dispatch
from process_model import InputError, empty_scenario


def export(process, scenario):
    data = dispatch("/api/defense-deck", {"process": process, "scenario": scenario})
    deck = Presentation(BytesIO(data))
    assert len(deck.slides) == len(Presentation(TEMPLATE).slides) + 1
    assert any(s.name == "Title" and s.text == "Команда FiveDegrees" for s in deck.slides[-1].shapes)
    slide = deck.slides[-2]
    assert slide.element.cSld.get("name") == SLIDE_NAME
    return slide


@pytest.mark.parametrize(("extra_wait", "expected_label", "minutes"), [
    (0, "Длительность цикла сохранена", "0 мин"),
    (-5, "Сокращение цикла на заявку", "5 мин"),
    (7, "Увеличение цикла на заявку", "7 мин"),
])
def test_export_follows_current_scenario(extra_wait, expected_label, minutes):
    process = EXAMPLE_PROCESSES["P001"]
    scenario = empty_scenario(process)
    scenario["comparison_context"] = {"monthly_volume": 123, "hourly_cost_rub": 456}
    step = process["steps"][0]
    if extra_wait:
        scenario["step_overrides"] = [{
            "step_id": step["step_id"], "technology": "manual", "rationale": "Проверка очереди",
            "waiting_min": step["waiting_min"] + extra_wait, "waiting_assumption": "Измерение на пилоте",
        }]
    slide = export(process, scenario)
    labels = {s.name: s.text for s in slide.shapes if s.has_text_frame}
    assert labels["Экономия"] == minutes
    assert labels["Описание экономии"] == expected_label
    assert "123 заявок/мес" in labels["Формула"]
    assert "456 ₽/ч" in labels["Формула"]
    table = next(s.table for s in slide.shapes if s.has_table)
    assert table.cell(3, 1).text == "313"
    assert table.cell(3, 2).text == str(313 + extra_wait)
    assert "P001" in slide.notes_slide.notes_text_frame.text
    if extra_wait:
        assert "Измерение на пилоте" in slide.notes_slide.notes_text_frame.text


def test_invalid_scenario_cannot_be_exported():
    process = EXAMPLE_PROCESSES["P001"]
    scenario = {**empty_scenario(process), "process_id": "unrelated"}
    with pytest.raises(InputError):
        dispatch("/api/defense-deck", {"process": process, "scenario": scenario})
