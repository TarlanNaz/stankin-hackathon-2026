import itertools
import random
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP.parent), str(APP)]

from app.server import EXAMPLE_PROCESSES, dispatch
from pilot import plan_pilot
from process_model import InputError


class PilotTests(unittest.TestCase):
    def plan(self, name, objective, mode, value):
        return dispatch("/api/pilot", {"process": EXAMPLE_PROCESSES[name], "objective": objective,
                                       "mode": mode, "value": value})

    def test_examples_transfer_to_real_scenario(self):
        for name, cycle, work in [("P001", 42.9, 6.9), ("P002", 134.5, 38.5), ("P003", 0, 0)]:
            for objective, maximum in [("cycle", cycle), ("work", work)]:
                plan = self.plan(name, objective, "target", 10_000)
                self.assertFalse(plan["reachable"])
                self.assertAlmostEqual(plan["gain_min"], maximum)
                self.assertEqual(plan["gain_min"], plan["maximum_gain_min"])
                result = dispatch("/api/propose", {"process": EXAMPLE_PROCESSES[name], "selected": plan["selected"]})
                metric = "cycle_saved_per_case_min" if objective == "cycle" else "active_saved_per_case_min"
                self.assertAlmostEqual(result["delta"][metric], maximum)
                if objective == "work":
                    self.assertFalse(any(m["technology"] == "workflow" for m in plan["selected"]))
                for before, after in zip(EXAMPLE_PROCESSES[name]["steps"], result["steps"]):
                    self.assertEqual(before["next_steps"], after["next_steps"])
                    if before["automation_policy"] == "manual_only":
                        self.assertEqual(before["processing_min"], after["processing_min"])

    def test_report_template_keeps_analyst_review(self):
        p = EXAMPLE_PROCESSES["P002"]
        result = dispatch("/api/propose", {"process": p, "selected": [{"step_id": "s3", "technology": "report_template"}]})
        edit, = result["scenario"]["step_overrides"]
        self.assertEqual(edit["technology"], "template_automation")
        self.assertIn("Аналитик", edit["human_control"])
        self.assertEqual(edit["processing_min"], 46.75)
        self.assertEqual(result["delta"]["active_saved_per_case_min"], 8.25)

    def test_boundaries_and_stable_ties(self):
        for objective in ("cycle", "work"):
            for mode in ("limit", "target"):
                self.assertEqual(self.plan("P003", objective, mode, 0)["selected"], [])
        plan = self.plan("P001", "cycle", "target", 36)
        self.assertTrue(plan["reachable"])
        self.assertEqual([s["step_id"] for s in plan["stages"]], ["s5", "s4"])
        plan = self.plan("P002", "work", "target", 30.25)
        self.assertTrue(plan["reachable"])
        self.assertEqual(len(plan["stages"]), 2)
        for mode, value in (("limit", 1.5), ("limit", True), ("limit", 7), ("target", -1),
                            ("target", float("nan")), ("unknown", 1)):
            with self.assertRaises(InputError):
                self.plan("P001", "cycle", mode, value)
        with self.assertRaises(InputError):
            self.plan("P001", "invalid", "limit", 1)
        with self.assertRaises(InputError):
            dispatch("/api/pilot", {"process": {}, "objective": "cycle", "mode": "limit", "value": 1})
        process, report = make_process([(2, 0), (1, 1), (2, 0)])
        self.assertEqual([s["step_id"] for s in plan_pilot(process, report, "cycle", "limit", 3)["stages"]],
                         ["0", "2", "1"])

    def test_budget_maximizes_gain_instead_of_gain_per_day(self):
        process, report = make_process([(60, 0), (100, 0), (120, 0)])
        r = plan_pilot(process, report, "cycle", "budget", 50, {"0": 10, "1": 20, "2": 30})
        self.assertEqual((r["gain_min"], r["spent_days"]), (220, 50))
        self.assertEqual({s["step_id"] for s in r["stages"]}, {"1", "2"})
        for value, estimates in [(366, {}), (True, {}), (1, {}), (0, {"0": 0, "1": -1, "2": 1}),
                                 (4, {"0": 1, "1": True, "2": 2})]:
            with self.assertRaises(InputError):
                plan_pilot(process, report, "cycle", "budget", value, estimates)

    def test_budget_matches_exhaustive_subsets_including_free_stages(self):
        rng = random.Random(1206)
        for _ in range(60):
            rows = [(rng.randrange(1, 8), rng.randrange(8)) for _ in range(rng.randrange(1, 8))]
            costs = [rng.randrange(6) for _ in rows]
            process, report = make_process(rows)
            budget = rng.randrange(13)
            for objective in ("cycle", "work"):
                options = []
                for size in range(len(rows) + 1):
                    for subset in itertools.combinations(range(len(rows)), size):
                        spend = sum(costs[i] for i in subset)
                        if spend <= budget:
                            work = sum(rows[i][0] for i in subset)
                            wait = sum(rows[i][1] for i in subset) if objective == "cycle" else 0
                            options.append((work + wait, work, -spend))
                plan = plan_pilot(process, report, objective, "budget", budget, dict(zip(map(str, range(len(rows))), costs)))
                self.assertEqual((plan["gain_min"], sum(s["work_min"] for s in plan["stages"]), -plan["spent_days"]),
                                 max(options))

    def test_matches_exhaustive_stage_subsets(self):
        rng = random.Random(2026)
        for _ in range(60):
            rows = [(rng.randrange(8), rng.randrange(8)) for _ in range(rng.randrange(1, 8))]
            process, report = make_process(rows)
            for objective in ("cycle", "work"):
                gains = [a + w if objective == "cycle" else a for a, w in rows]
                best = [max(sum(p) for p in itertools.combinations(gains, k)) for k in range(len(rows) + 1)]
                for k, expected in enumerate(best):
                    self.assertEqual(plan_pilot(process, report, objective, "limit", k)["gain_min"], expected)
                for target in (0, rng.randrange(sum(gains) + 2), sum(gains), sum(gains) + 1):
                    plan = plan_pilot(process, report, objective, "target", target)
                    self.assertEqual(plan["reachable"], target <= best[-1])
                    if plan["reachable"]:
                        self.assertEqual(len(plan["stages"]), next(k for k, g in enumerate(best) if g >= target))


def make_process(rows):
    steps, findings = [], []
    for i, (work, wait) in enumerate(rows):
        sid = str(i)
        steps.append({"step_id": sid, "name": "Этап " + sid})
        measures = [{"technology": tech, "hypothesis": {"before_min": 20, "after_min": 20 - gain, "field": field}}
                    for tech, field, gain in (("rules", "processing_min", work), ("workflow", "waiting_min", wait))]
        findings.append({"step_id": sid, "measures": measures})
    return {"steps": steps}, {"findings": list(reversed(findings))}
