"""Embed the current comparison in the team's editable defense presentation."""

from copy import deepcopy
from io import BytesIO
from pathlib import Path
from textwrap import shorten

from pptx import Presentation


TEMPLATE = Path(__file__).resolve().parents[1] / "alpha-bank" / "demo" / "FiveDegrees.pptx"
CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
SLIDE_NAME = "FiveDegrees — контрольный прогон"


def number(value):
    if value and (abs(value) >= 1e9 or abs(value) < 0.01):
        return f"{value:.2e}".replace(".", ",")
    return f"{value:,.2f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")


def set_label(frame, text):
    # Reuse the template's font, alignment and table styles.
    runs = frame.paragraphs[0].runs
    runs[0].text = text
    for extra in runs[1:]:
        extra.text = ""


def result_slide(deck):
    for slide in deck.slides:
        if slide.element.cSld.get("name") == SLIDE_NAME:
            return slide

    source = next(slide for slide in deck.slides if any(s.name == "Описание экономии" for s in slide.shapes))
    target = deck.slides.add_slide(source.slide_layout)
    tree = target.shapes._spTree
    for placeholder in list(target.shapes):
        tree.remove(placeholder.element)
    # This layout consists entirely of native text, geometry and a native table.
    for shape in source.shapes:
        tree.insert_element_before(deepcopy(shape.element), "p:extLst")
    target.element.cSld.set("name", SLIDE_NAME)

    # PowerPoint enumerates slides by this list, independently of their part names.
    ids = deck.slides._sldIdLst
    new_id, team_id = ids[-1], ids[-2]
    team_id.addprevious(new_id)
    return target


def comparison_deck(process, result):
    deck = Presentation(TEMPLATE)
    slide = result_slide(deck)
    shapes = {shape.name: shape for shape in slide.shapes}
    delta, context, scenario = result["delta"], result["context"], result["scenario"]
    cycle = delta["cycle_saved_per_case_min"]
    hours = delta["monthly_labor_hours_saved"]
    subtitle = shorten(" ".join(process["name"].split()), width=64, placeholder="…")
    cycle_label = "Длительность цикла сохранена"
    if cycle:
        cycle_label = "Сокращение цикла на заявку" if cycle > 0 else "Увеличение цикла на заявку"
    hours_label = "Без изменения трудозатрат"
    if hours:
        work = "Высвобождаемый труд" if hours > 0 else "Дополнительный труд"
        hours_label = f"{work} · {number(abs(hours))} ч/мес"
    paired = zip(process["steps"], result["steps"])
    original, edited = max(paired, key=lambda pair: (
        abs(pair[0]["processing_min"] - pair[1]["processing_min"])
        + abs(pair[0]["waiting_min"] - pair[1]["waiting_min"])
    ))
    detail = "Длительности этапов сохранены."
    if (original["processing_min"], original["waiting_min"]) != (edited["processing_min"], edited["waiting_min"]):
        stage = shorten(" ".join(original["name"].split()), width=34, placeholder="…")
        field = max(("processing_min", "waiting_min"), key=lambda f: abs(original[f] - edited[f]))
        indicator = "работа" if field == "processing_min" else "ожидание"
        detail = f"«{stage}» · {indicator} {number(original[field])} → {number(edited[field])} мин."
    labels = {
        "Title": "Проверка на новом процессе",
        "Subtitle": subtitle,
        "Экономия": f"{number(abs(cycle))} мин",
        "Описание экономии": cycle_label,
        "Часы": hours_label,
        "Формула": f"{number(context['monthly_volume'])} заявок/мес · {number(context['hourly_cost_rub'])} ₽/ч. {detail}",
    }
    for key, text in labels.items():
        set_label(shapes[key].text_frame, text)
    table = next(shape.table for shape in slide.shapes if shape.has_table)
    for row, metric in enumerate(("active_minutes", "waiting_minutes", "cycle_minutes"), start=1):
        for col, version in enumerate(("as_is", "to_be"), start=1):
            set_label(table.cell(row, col).text_frame, number(result[version][metric]))

    notes = [
        f"Процесс {process['process_id']} · {process['name']}",
        f"Сценарий {scenario['scenario_id']} · {scenario['name']}",
        "Покажите исходный JSON и объясните одно из изменений за 15 секунд.",
        f"Расчётное изменение затрат на труд за месяц (до минус после) — {number(delta['gross_labor_saving_rub_per_month'])} ₽. Расходы на внедрение учитываются отдельно.",
    ]
    for edit in scenario["step_overrides"]:
        parts = [edit["step_id"], edit["technology"], edit["rationale"]]
        for field in ("processing_assumption", "waiting_assumption", "human_control"):
            if edit.get(field):
                parts.append(edit[field])
        notes.append(" · ".join(parts))
    slide.notes_slide.notes_text_frame.text = "\n".join(notes)
    stream = BytesIO()
    deck.save(stream)
    return stream.getvalue()
