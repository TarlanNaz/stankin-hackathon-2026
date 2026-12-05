import json
import random
import sys
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP.parent), str(APP)]

from app.server import EXAMPLE_PROCESSES, dispatch
from process_model import InputError
from queue_events import MINUTE_US, observe


class QueueEventTests(unittest.TestCase):
    def setUp(self):
        self.raw = (APP / "demo/queue-events-P002.json").read_text(encoding="utf-8")
        self.log = json.loads(self.raw)
        self.process = EXAMPLE_PROCESSES["P002"]

    def analyze(self, log):
        return dispatch("/api/queue-events", {"process": self.process, "log": log})

    def test_sample_and_effect_on_real_selection(self):
        report = self.analyze(self.raw)
        row, = report["stages"]
        self.assertEqual((row["count"], row["mean_wait"], row["mean_blocked"], row["mean_available"],
                          row["p90_available"], row["nominal_min"]), (3, 480, 468, 12, 14, 96))
        self.assertEqual(report["caps"], {"s4": 12})
        plan = dispatch("/api/pilot", {"process": self.process, "mode": "limit", "objective": "cycle", "value": 1,
                                       "queue_risk": {"bounds": {"s4": {"high": report["caps"]["s4"]}}}})
        self.assertEqual((plan["stages"][0]["step_id"], plan["gain_min"]), ("s1", 18))
        exported = dispatch("/api/compare", {"process": self.process, "scenario": plan["scenario"]})["scenario"]
        self.assertIn("s4 — 0–12", exported["note"])
        self.assertEqual([o["step_id"] for o in exported["step_overrides"]], ["s1"])

    def test_interval_union_against_independent_minute_mask(self):
        rng = random.Random(1603)
        origin = datetime(2026, 1, 1, tzinfo=timezone.utc)
        def stamp(i):
            return (origin + timedelta(minutes=i)).isoformat()
        for _ in range(100):
            spans = [sorted([rng.randint(-30, 95), rng.randint(-30, 95)]) for _ in range(rng.randrange(12))]
            blocked = [{"from": stamp(a), "to": stamp(b)} for a, b in spans]
            total, removed = observe({"ready_at": stamp(0), "started_at": stamp(60), "blocked": blocked}, "test")
            expected = sum(any(a <= minute < b for a, b in spans) for minute in range(60))
            self.assertEqual((total, removed), (60 * MINUTE_US, expected * MINUTE_US))

    def test_invalid_and_partial_inputs(self):
        for edit in [{"step_id": "absent"}, {"started_at": "yesterday"}, {"ready_at": "2026-11-02T09:00"},
                     {"started_at": "2026-01-01T22:00:00Z"}, {"case_id": ""}, {"blocked": [[]]},
                     {"blocked": [{"from": "2026-02-01T01:00Z", "to": "2026-01-01T00:00Z"}]}]:
            log = deepcopy(self.log)
            log["events"][0].update(edit)
            with self.assertRaises(InputError):
                self.analyze(log)
        for log in [{**self.log, "process_id": "P001"}, {**self.log, "events": []},
                    {**self.log, "events": [self.log["events"][0]] * 2}]:
            with self.assertRaises(InputError):
                self.analyze(log)
        self.log["events"] = [{**self.log["events"][0], "step_id": "s1", "blocked": []}]
        result = self.analyze(self.log)
        self.assertEqual(result["caps"], {})
        self.assertEqual(result["stages"][0]["mean_available"], 480)
        self.assertIsNone(result["stages"][0]["nominal_min"])

    def test_identical_instants_and_small_limit_round_down(self):
        event = self.log["events"][0]
        event.update({"ready_at": "2026-01-01T06:00:00Z", "started_at": "2026-01-01T09:00:01+03:00", "blocked": []})
        self.assertEqual(self.analyze({"process_id": "P002", "events": [event]})["caps"], {"s4": 0.01})
        event["started_at"] = "2026-01-01T06:00:00Z"
        self.assertEqual(self.analyze({"process_id": "P002", "events": [event]})["caps"], {"s4": 0})
