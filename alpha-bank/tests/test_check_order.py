import itertools
import json
import random
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP), str(APP.parent)]

from app.server import dispatch
from check_order import analyze_checks
from process_model import InputError


def checks(durations):
    return [{"name": "Проверка " + str(i), "duration_ms": t} for i, t in enumerate(durations)]


def replay_rows(order, outcomes, durations):
    calls = elapsed = passed = 0
    for bits, count in outcomes.items():
        for i in order:
            calls += count
            elapsed += durations[i] * count
            if bits[i] == "0":
                break
        else:
            passed += count
    return calls, elapsed, passed


class CheckOrderTests(unittest.TestCase):
    def test_exact_against_all_permutations(self):
        rng = random.Random(4801)
        for n in range(1, 7):
            for _ in range(4):
                durations = [rng.randrange(6) for i in range(n)]
                rows = {format(m, f"0{n}b"): rng.randrange(1, 8) for m in range(1 << n) if rng.random() < 0.6}
                rows.setdefault("1" * n, 3)
                result = analyze_checks({"checks": checks(durations), "outcomes": rows})
                sample = result["samples"]["train"]
                possible = [(replay_rows(p, rows, durations), p) for p in itertools.permutations(range(n))]
                for label in ("fewest", "fastest"):
                    def key(plan):
                        (calls, elapsed, _), order = plan
                        return (calls, elapsed, order) if label == "fewest" else (elapsed, calls, order)
                    (calls, elapsed, accepted), order = min(possible, key=key)
                    self.assertEqual(result["orders"][label], list(order))
                    self.assertEqual((sample["plans"][label]["calls"], sample["plans"][label]["duration_ms"]),
                                     (calls, elapsed))
                    self.assertEqual(sample["passed"], accepted)
                    self.assertEqual(sum(sample["plans"][label]["reached"]), calls)

    def test_overlapping_failures_defeat_a_greedy_first_choice(self):
        freq = [5, 12, 14, 8, 8, 13, 10, 14]
        rows = {format(i, "03b"): count for i, count in enumerate(freq)}
        r = analyze_checks({"checks": checks([1, 1, 1]), "outcomes": rows})
        self.assertEqual(r["samples"]["train"]["plans"]["original"]["calls"], 153)
        self.assertEqual(r["samples"]["train"]["plans"]["fewest"]["calls"], 152)
        self.assertEqual(r["orders"]["fewest"], [1, 2, 0])

    def test_control_sample_replays_fixed_orders_even_if_worse(self):
        r = analyze_checks({"checks": checks([1, 1]), "outcomes": {"10": 10}, "holdout_outcomes": {"01": 20}})
        self.assertEqual(r["orders"]["fewest"], [1, 0])
        train, holdout = (r["samples"][k]["plans"] for k in ("train", "holdout"))
        self.assertLess(train["fewest"]["calls"], train["original"]["calls"])
        self.assertGreater(holdout["fewest"]["calls"], holdout["original"]["calls"])

    def test_synthetic_profile_and_both_objectives(self):
        raw = (APP / "demo/check-outcomes.json").read_text(encoding="utf-8")
        r = dispatch("/api/check-order", {"profile": raw})
        train, control = (r["samples"][k] for k in ("train", "holdout"))
        self.assertEqual((train["cases"], train["passed"], control["cases"], control["passed"]), (1000, 560, 500, 285))
        self.assertEqual([r["orders"][k] for k in ("fewest", "fastest")], [[1, 2, 0], [2, 1, 0]])
        expected = [(2620, 19_500_000), (2255, 13_305_000), (2290, 12_485_000),
                    (1310, 9_750_000), (1133, 6_735_000), (1161, 6_367_000)]
        self.assertEqual([(v["calls"], v["duration_ms"]) for s in (train, control) for v in s["plans"].values()], expected)

    def test_limits_and_no_gain(self):
        n = 12
        r = analyze_checks({"checks": checks(range(n)), "outcomes": {"1" * n: 1_000_000}})
        self.assertEqual(r["orders"]["fewest"], list(range(n)))
        self.assertEqual(r["samples"]["train"]["plans"]["fastest"]["calls"], 12_000_000)
        for profile in (None, {}, {"checks": checks(range(13)), "outcomes": {}},
                        {"checks": checks([True]), "outcomes": {"1": 1}},
                        {"checks": checks([2, 2]), "outcomes": {"1?": 2}},
                        {"checks": checks([1]), "outcomes": {"1": -1}},
                        {"checks": checks([1]), "outcomes": {"1": 1_000_001}},
                        {"checks": checks([1]), "outcomes": {"1": 1}, "holdout_outcomes": {}},
                        {"checks": checks([1]) * 2, "outcomes": {"11": 1}}):
            with self.assertRaises(InputError):
                analyze_checks(profile)
        with self.assertRaisesRegex(InputError, "дважды"):
            dispatch("/api/check-order", {"profile": '{"checks":[],"outcomes":{"1":1,"1":2}}'})
