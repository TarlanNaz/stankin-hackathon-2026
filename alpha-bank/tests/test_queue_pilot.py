import itertools
import random
import sys
import unittest
from fractions import Fraction
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP.parent), str(APP)]

from app.server import EXAMPLE_PROCESSES, dispatch
from process_model import InputError
from robust_pilot import Option, solve


def subsets(indices):
    return itertools.chain.from_iterable(itertools.combinations(indices, k) for k in range(len(indices) + 1))


def adverse_gain(items, selected, limit):
    choices = (set(t) for t in subsets(selected) if len(t) <= limit)
    return min(sum((items[i].work + (items[i].low if i in bad else items[i].high) for i in selected), Fraction(0))
               for bad in choices)


class QueuePilotTests(unittest.TestCase):
    def plan(self, name, risk, cap=1):
        p = EXAMPLE_PROCESSES[name]
        return dispatch("/api/pilot", {"process": p, "objective": "cycle", "mode": "limit",
                                       "value": cap, "queue_risk": risk})

    def test_examples_and_break_even(self):
        plan = self.plan("P002", {})
        self.assertEqual((plan["gain_min"], plan["threshold"]["minutes"], plan["threshold"]["percent"]), (96, 18, 3.75))
        for floor, gain, step in [(0, 18, "s1"), (10, 18, "s1"), (18, 18, "s1"), (30, 30, "s4")]:
            result = self.plan("P002", {"failures": 1, "bounds": {"s4": {"low": floor}}})
            self.assertEqual((result["gain_min"], result["stages"][0]["step_id"]), (gain, step))
        result = self.plan("P001", {"failures": 1}, 2)
        self.assertEqual((result["gain_min"], result["nominal_gain_min"]), (12, 36))
        self.assertEqual({s["step_id"] for s in result["stages"] if s["adverse"]}, {"s5"})
        both = self.plan("P001", {"failures": 2}, 2)
        self.assertAlmostEqual(both["gain_min"], 6.9)
        self.assertEqual({s["step_id"] for s in both["stages"]}, {"s2", "s3"})
        self.assertEqual(self.plan("P003", {"failures": 1})["stages"], [])

    def test_selected_plan_survives_official_round_trip(self):
        for name, risk, count in (("P001", {"failures": 1}, 2),
                                  ("P002", {"failures": 1, "bounds": {"s4": {"low": 30, "high": 50}}}, 1),
                                  ("P002", {"bounds": {"s4": {"high": 35.25}}}, 1),
                                  ("P003", {}, 4)):
            plan = self.plan(name, risk, count)
            scenario = plan["scenario"]
            scenario["comparison_context"] = {"monthly_volume": 700, "hourly_cost_rub": 900}
            compare = dispatch("/api/compare", {"process": EXAMPLE_PROCESSES[name], "scenario": scenario})
            self.assertAlmostEqual(compare["delta"]["cycle_saved_per_case_min"], plan["gain_min"])
            self.assertEqual(compare["context"]["monthly_volume"], 700)
            self.assertEqual([(s["step_id"], s["next_steps"]) for s in compare["steps"]],
                             [(s["step_id"], s["next_steps"]) for s in EXAMPLE_PROCESSES[name]["steps"]])
            for edit in scenario["step_overrides"]:
                if "waiting_min" in edit:
                    self.assertIn("В этом варианте учтено", edit["waiting_assumption"])
        p = self.plan("P001", {"failures": 1}, 2)["scenario"]
        edit = next(s for s in p["step_overrides"] if s["step_id"] == "s5")
        self.assertEqual((edit["technology"], edit["waiting_min"]), ("manual", 120))

    def test_caps_and_invalid_inputs(self):
        result = self.plan("P002", {"bounds": {"s4": {"high": 12}}})
        self.assertEqual(result["stages"][0]["step_id"], "s1")
        for risk in ([0], {"failures": True}, {"failures": -1}, {"failures": 6}, {"bad": 1},
                     {"bounds": {"s4": {"high": 97}}}, {"bounds": {"s4": {"low": 10, "high": 9}}},
                     {"bounds": {"s3": {"low": 1}}}, {"bounds": {"s4": {"low": float("inf")}}}):
            with self.assertRaises(InputError):
                self.plan("P002", risk)

    def test_against_all_subsets_and_all_adverse_scenarios(self):
        rng = random.Random(1601)
        for _ in range(65):
            n = rng.randint(1, 7)
            items = []
            for _ in range(n):
                low, high = sorted([rng.randrange(6), rng.randrange(8)])
                items.append(Option(Fraction(rng.randrange(7), 4), Fraction(low, 4), Fraction(high, 4), rng.randrange(5)))
            gamma = rng.randrange(n + 1)
            profiles = [(s, adverse_gain(items, s, gamma), sum(items[i].days for i in s))
                        for s in subsets(range(n))]
            for mode, value in [("limit", rng.randrange(n + 1)), ("budget", rng.randrange(12)),
                                ("target", rng.randrange(20) / 4)]:
                selected, adverse = solve(items, mode, value, gamma)
                self.assertEqual(len(selected), len(set(selected)))
                gain = sum(items[i].work + (items[i].low if i in adverse else items[i].high) for i in selected)
                self.assertEqual(gain, adverse_gain(items, selected, gamma))
                if mode == "target":
                    feasible = [p for p in profiles if p[1] >= value]
                    if feasible:
                        self.assertEqual(len(selected), min(len(p[0]) for p in feasible))
                        self.assertGreaterEqual(gain, value)
                    else:
                        self.assertEqual(gain, max(p[1] for p in profiles))
                else:
                    feasible = [p for p in profiles if (p[2] if mode == "budget" else len(p[0])) <= value]
                    self.assertLessEqual(sum(items[i].days for i in selected) if mode == "budget" else len(selected), value)
                    self.assertEqual(gain, max(p[1] for p in feasible))

    def test_zero_day_queue_can_protect_a_budgeted_portfolio(self):
        items = [Option(0, 0, 10, 0), Option(0, 0, 9, 2), Option(0, 0, 8, 4), Option(1, 0, 7, 3)]
        chosen, adverse = solve(items, "budget", 2, 1)
        self.assertEqual((chosen, adverse), ([0, 1], {0}))
        self.assertEqual(adverse_gain(items, chosen, 1), 9)

    def test_zero_effect_requires_no_pilot(self):
        items = [Option(Fraction(0), Fraction(0), Fraction(1), 0)]
        for mode, value in (("limit", 1), ("budget", 0), ("target", 0), ("target", 6)):
            self.assertEqual(solve(items, mode, value, 1), ([], set()))
