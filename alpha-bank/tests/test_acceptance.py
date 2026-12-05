import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
sys.path.insert(0, str(APP.parent))

from app.server import dispatch, read_json
from process_model import InputError, compare, empty_scenario
from recommendations.recommendations import analyze_process
from scenario_adapter import scenario_from_selection


def fixture(name):
    return json.loads((APP / "examples" / (name + ".json")).read_text("utf-8-sig"))


EXPECTED = json.loads(Path(__file__).with_name("expected_public_metrics.json").read_text("utf-8-sig"))


class PublicAcceptance(unittest.TestCase):
    def setUp(self):
        self.p = fixture("P001")
        self.s = fixture("scenario_P001_to_be")

    def scenario(self, sid, tech="manual", **values):
        s = empty_scenario(self.p)
        s["step_overrides"] = [{"step_id": sid, "technology": tech, "rationale": "Проверка изменения.", **values}]
        return s

    def assertMetrics(self, actual, expected):
        for key, value in EXPECTED[expected].items():
            with self.subTest(metric=key):
                self.assertAlmostEqual(actual[key], value, delta=0.01)

    def test_p01_import_and_graph(self):
        out = dispatch("/api/open", {"process": json.dumps(self.p)})
        steps = out["comparison"]["steps"]
        self.assertEqual(len(steps), 6)
        self.assertEqual([s["next_steps"] for s in steps], [[s["step_id"]] for s in steps[1:]] + [[]])

    def test_p02_original_metrics(self):
        self.assertMetrics(compare(self.p)["as_is"], "P001_as_is")

    def test_p03_reference_scenario(self):
        original = deepcopy(self.p)
        result = compare(self.p, self.s)
        self.assertMetrics(result["to_be"], "P001_to_be")
        self.assertMetrics(result["delta"], "P001_delta")
        self.assertEqual(self.p, original)
        for before, after in zip(self.p["steps"], result["steps"]):
            for key in ("step_id", "name", "role", "next_steps", "automation_policy", "action_type"):
                self.assertEqual(before[key], after[key])

    def test_p04_volume_applies_to_both_states(self):
        baseline = compare(self.p, self.s)
        doubled = compare(self.p, {**self.s, "comparison_context": {"monthly_volume": 2000}})
        for state in ("as_is", "to_be"):
            for key in ("monthly_labor_hours", "monthly_labor_cost_rub"):
                self.assertEqual(doubled[state][key], 2 * baseline[state][key])
            self.assertEqual(doubled[state]["cycle_minutes"], baseline[state]["cycle_minutes"])
        self.assertEqual(compare(self.p, self.s), baseline)

    def test_p05_rate_applies_to_both_states(self):
        base = compare(self.p, self.s)
        new = compare(self.p, {**self.s, "comparison_context": {"hourly_cost_rub": 1500}})
        for state in ("as_is", "to_be"):
            self.assertEqual(new[state]["monthly_labor_cost_rub"], base[state]["monthly_labor_cost_rub"] * 1.25)
            self.assertEqual(new[state]["monthly_labor_hours"], base[state]["monthly_labor_hours"])
            self.assertEqual(new[state]["cycle_minutes"], base[state]["cycle_minutes"])

    def test_p06_negative_time(self):
        self.p["steps"][0]["processing_min"] = -1
        with self.assertRaisesRegex(InputError, "processing_min.*0"):
            compare(self.p)

    def test_p07_unknown_next_step(self):
        self.p["steps"][0]["next_steps"] = ["missing"]
        with self.assertRaisesRegex(InputError, "next_steps.*missing"):
            compare(self.p)

    def test_p08_second_process(self):
        p = fixture("P002")
        p["process_id"] = "другой-процесс"
        result = dispatch("/api/open", {"process": p})
        self.assertMetrics(result["comparison"]["as_is"], "P002_as_is")
        self.assertEqual(result["report"]["process_id"], p["process_id"])

    def test_p09_no_change(self):
        p = fixture("P003")
        data = dispatch("/api/open", {"process": p})
        self.assertMetrics(data["comparison"]["as_is"], "P003_as_is")
        self.assertEqual(data["report"]["status"], "no_change")
        self.assertTrue(data["report"]["summary"])
        self.assertEqual(data["report"]["findings"], [])
        result = dispatch("/api/propose", {"process": p, "selected": []})
        self.assertEqual(result["to_be"], result["as_is"])

    def test_p10_manual_only(self):
        for s in (self.scenario("s5", "rpa"), self.scenario("s5", processing_min=5, processing_assumption="Робот")):
            with self.assertRaisesRegex(InputError, "вручную"):
                compare(self.p, s)
        s = self.scenario("s5", waiting_min=96, waiting_assumption="Выделить окно руководителя для очереди.")
        step = compare(self.p, s)["steps"][4]
        self.assertEqual((step["processing_min"], step["waiting_min"]), (10, 96))

    def test_p11_direct_value_and_factor_conflict(self):
        for field in ("processing", "waiting"):
            with self.subTest(field=field), self.assertRaisesRegex(InputError, "один способ"):
                compare(self.p, self.scenario("s2", **{field + "_min": 0, field + "_factor": 0, field + "_assumption": "Тест"}))

    def test_p12_factor_applies_to_original(self):
        s = self.scenario("s2", processing_factor=0.5, processing_assumption="Проверка занимает половину времени.")
        for _ in range(2):
            self.assertEqual(compare(self.p, s)["steps"][1]["processing_min"], 9)
        self.assertEqual(self.p["steps"][1]["processing_min"], 18)

    def test_p13_foreign_and_duplicate_ids(self):
        unknown = self.scenario("missing")
        duplicate = deepcopy(self.s)
        duplicate["step_overrides"].append(duplicate["step_overrides"][0])
        for s, msg in [(unknown, "неизвестный"), (duplicate, "дважды"), ({**self.s, "process_id": "P002"}, "другому")]:
            with self.subTest(msg=msg), self.assertRaisesRegex(InputError, msg):
                compare(self.p, s)

    def test_p14_human_review(self):
        s = self.scenario("s2", "llm_assistant")
        with self.assertRaisesRegex(InputError, "human_control"):
            compare(self.p, s)
        s["step_overrides"][0]["human_control"] = "Специалист сверяет документы и подтверждает результат."
        self.assertEqual(compare(self.p, s)["steps"][1]["automation_policy"], "human_review")

    def test_p15_waiting_has_separate_assumption(self):
        s = self.scenario("s1", "rules_api", processing_min=4, processing_assumption="Формы приходят через API.")
        result = compare(self.p, s)
        self.assertEqual(result["steps"][0]["waiting_min"], 12)
        s["step_overrides"][0]["waiting_factor"] = 0.5
        with self.assertRaisesRegex(InputError, "waiting_assumption"):
            compare(self.p, s)

    def test_p16_reset_restores_snapshot(self):
        original = deepcopy(self.p)
        self.s["comparison_context"] = {"monthly_volume": 10, "hourly_cost_rub": 1}
        changed = dispatch("/api/compare", {"process": self.p, "scenario": self.s})
        reset = dispatch("/api/compare", {"process": self.p, "scenario": None})
        self.assertNotEqual(changed["to_be"], reset["to_be"])
        self.assertEqual(reset["to_be"], reset["as_is"])
        self.assertMetrics(reset["as_is"], "P001_as_is")
        self.assertEqual(reset["context"], {"monthly_volume": 1000, "hourly_cost_rub": 1200})
        self.assertEqual(self.p, original)


class IntegrationEdges(unittest.TestCase):
    def test_import_reports_multiple_fields_from_the_shared_validator(self):
        process = fixture("P001")
        process["monthly_volume"] = 0
        process["steps"][0]["waiting_min"] = -1
        with self.assertRaises(InputError) as caught:
            dispatch("/api/open", {"process": process})
        self.assertIn("monthly_volume", str(caught.exception))
        self.assertIn("steps[0].waiting_min", str(caught.exception))

    def test_schemas_match_the_case_files(self):
        for name in ("process.schema.json", "to_be.schema.json"):
            with self.subTest(schema=name):
                official = json.loads((APP / "schemas" / name).read_text("utf-8-sig"))
                shared = json.loads((APP.parent / "app" / "schemas" / name).read_text("utf-8-sig"))
                self.assertEqual(official, shared)

    def test_reopening_a_saved_scenario_revalidates_its_context(self):
        process, scenario = fixture("P001"), fixture("scenario_P001_to_be")
        scenario["comparison_context"] = {"monthly_volume": 2000, "hourly_cost_rub": 1500}
        reopened = dispatch("/api/open", {"process": process, "scenario": scenario})
        self.assertEqual(reopened["comparison"], compare(process, scenario))
        self.assertEqual(reopened["report"], analyze_process(process))
        with self.assertRaises(InputError):
            dispatch("/api/open", {"process": fixture("P002"), "scenario": scenario})

    def test_example_scenario_requires_the_original_fixture(self):
        process = fixture("P001")
        self.assertEqual(dispatch("/api/open", {"process": process})["example_scenario"], "scenario_P001_to_be")
        process["steps"][0]["processing_min"] += 1
        custom = dispatch("/api/open", {"process": process})
        self.assertIsNone(custom["example_scenario"])
        self.assertIsNone(custom["current_example"])

    def test_example_catalog_tracks_the_input_files(self):
        for name in ("P001", "P002", "P003"):
            sample = fixture(name)
            opened = dispatch("/api/open", {"process": sample})
            self.assertEqual(opened["current_example"], name)
            entry = next(item for item in opened["examples"] if item["file"] == name)
            self.assertEqual(entry["name"], sample["name"])
            self.assertEqual(entry["step_count"], len(sample["steps"]))
            self.assertEqual(entry["cycle_minutes"], opened["comparison"]["as_is"]["cycle_minutes"])

    def test_new_fractional_process_survives_scenario_round_trip(self):
        rows = [
            ("register", "Регистрация возврата", "Оператор", "data_entry", 5.5, 3, "allow"),
            ("verify", "Проверка обращения", "Специалист", "document_analysis", 12.5, 9.25, "human_review"),
            ("sign", "Подтверждение возврата", "Руководитель", "approval", 8, 32.75, "manual_only"),
            ("notice", "Уведомление", "Сервис", "notification", 2, 1, "allow"),
        ]
        steps = [{"step_id": sid, "name": name, "role": role, "action_type": action, "processing_min": work,
                  "waiting_min": wait, "automation_policy": policy,
                  "next_steps": [rows[i + 1][0]] if i + 1 < len(rows) else []}
                 for i, (sid, name, role, action, work, wait, policy) in enumerate(rows)]
        process = {"process_id": "AUDIT-64", "name": "Возврат по договору", "monthly_volume": 720,
                   "hourly_cost_rub": 900, "steps": steps}
        opened = dispatch("/api/open", {"process": json.dumps(process)})
        self.assertIsNone(opened["current_example"])
        self.assertEqual(opened["comparison"]["as_is"]["cycle_minutes"], 74)
        scenario = empty_scenario(process)
        scenario["step_overrides"] = [{
            "step_id": "verify", "technology": "ocr_llm_human_review", "rationale": "Подготовить черновик ответа.",
            "processing_factor": 0.8, "processing_assumption": "Учитываем время сверки специалистом.",
            "waiting_min": 5.25, "waiting_assumption": "Проверить время назначения по меткам очереди.",
            "human_control": "Специалист сверяет документы и подтверждает возврат.",
        }]
        result = dispatch("/api/compare", {"process": process, "scenario": scenario})
        self.assertEqual([s["next_steps"] for s in result["steps"]], [s["next_steps"] for s in steps])
        self.assertEqual([s["step_id"] for s in result["steps"]], [s["step_id"] for s in steps])
        self.assertEqual(result["to_be"]["cycle_minutes"], 67.5)
        self.assertEqual(result["delta"]["monthly_labor_hours_saved"], 30)
        self.assertEqual(result["delta"]["gross_labor_saving_rub_per_month"], 27000)
        replay = dispatch("/api/compare", {"process": process, "scenario": json.dumps(result["scenario"])})
        self.assertEqual(replay, result)

    def test_waiting_sensitivity_preserves_work_and_extra_delays(self):
        p = fixture("P001")
        s = fixture("scenario_P001_to_be")
        r = compare(p, s)
        self.assertEqual(r["sensitivity"], {"planned_waiting_cut": 39, "cycle_without_waiting_cuts": 287})
        s["step_overrides"][0]["waiting_min"] = 20  # The added delay remains even at zero realized cuts.
        r = compare(p, s)
        self.assertEqual(r["sensitivity"]["planned_waiting_cut"], 33)
        self.assertEqual(r["sensitivity"]["cycle_without_waiting_cuts"], 295)
        self.assertEqual(r["delta"]["gross_labor_saving_rub_per_month"], 520000)

    def test_adapter_merges_waiting_and_processing(self):
        p = fixture("P001")
        p["steps"][1]["waiting_min"] = 180
        report = analyze_process(p)
        selected = [{"step_id": "s2", "technology": tech} for tech in ("workflow", "genai")]
        result = dispatch("/api/propose", {"process": p, "selected": selected})
        e, = result["scenario"]["step_overrides"]
        self.assertEqual(e["technology"], "ocr_llm_human_review")
        self.assertIn(p["steps"][1]["role"], e["human_control"])
        self.assertIn("processing_assumption", e)
        self.assertIn("waiting_assumption", e)
        self.assertEqual(result["steps"][1]["waiting_min"], 144)
        selected.pop()
        e, = scenario_from_selection(p, report, selected)["step_overrides"]
        self.assertEqual(e["technology"], "none")
        self.assertNotIn("processing_min", e)

    def test_manual_queue_and_rule_translation(self):
        p = fixture("P001")
        selected = [{"step_id": "s5", "technology": "workflow"}, {"step_id": "s3", "technology": "rules"}]
        result = dispatch("/api/propose", {"process": p, "selected": selected})
        edits = {e["step_id"]: e for e in result["scenario"]["step_overrides"]}
        self.assertEqual(set(edits), {"s3", "s5"})
        self.assertEqual(edits["s3"]["technology"], "rules_api")
        self.assertEqual(edits["s5"]["technology"], "manual")
        self.assertNotIn("processing_min", edits["s5"])
        with self.assertRaisesRegex(InputError, "отсутствует"):
            dispatch("/api/propose", {"process": p, "selected": [{"step_id": "s5", "technology": "genai"}]})

    def test_input_order_is_binding(self):
        p = fixture("P001")
        p["steps"][1], p["steps"][2] = p["steps"][2], p["steps"][1]
        with self.assertRaisesRegex(InputError, "порядку"):
            compare(p)

    def test_zero_and_negative_savings(self):
        p = fixture("P003")
        for step in p["steps"]:
            step.update(processing_min=0, waiting_min=0)
        s = empty_scenario(p)
        s["step_overrides"].append({"step_id": p["steps"][0]["step_id"], "technology": "none",
                                    "rationale": "Дополнительная сверка.", "processing_min": 1,
                                    "processing_assumption": "Проверка вручную."})
        result = compare(p, s)
        self.assertIsNone(result["delta"]["active_reduction_percent"])
        self.assertIsNone(result["delta"]["cycle_reduction_percent"])
        self.assertLess(result["delta"]["gross_labor_saving_rub_per_month"], 0)

    def test_invalid_json_and_nonfinite_numbers(self):
        for raw in (b'{', b'{"a":1,"a":2}', b'{"x":1e9999}', b'{"x":NaN}'):
            with self.subTest(raw=raw), self.assertRaises(InputError):
                read_json(raw)

    def test_reference_scenario_round_trip(self):
        p = fixture("P001")
        s = fixture("scenario_P001_to_be")
        self.assertEqual(dispatch("/api/compare", {"process": p, "scenario": json.dumps(s)})["scenario"], s)
        with self.assertRaisesRegex(InputError, "объект"):
            dispatch("/api/compare", {"process": p, "scenario": "null"})

    def test_schema_rejects_bad_types_and_unknown_fields(self):
        p = fixture("P001")
        for invalid in ({**p, "monthly_volume": True}, {**p, "other": 1}, {**p, "steps": []}):
            with self.assertRaises(InputError):
                compare(invalid)
        s = empty_scenario(p)
        for field in ("next_steps", "automation_policy", "role"):
            s["step_overrides"] = [{"step_id": "s1", "technology": "none", "rationale": "Без изменений", field: "x"}]
            with self.assertRaisesRegex(InputError, "лишние поля"):
                compare(p, s)
