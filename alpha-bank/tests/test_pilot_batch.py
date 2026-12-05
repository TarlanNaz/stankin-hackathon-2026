import base64
import csv
import io
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP.parent), str(APP)]

from app.server import EXAMPLE_PROCESSES, dispatch
from process_model import InputError
import pilot_batch


def current(name="P002", **changes):
    settings = {"process": EXAMPLE_PROCESSES[name], "mode": "limit", "objective": "cycle", "value": 1}
    return dispatch("/api/pilot", {**settings, **changes})


def item(name, process):
    return {"name": name, "text": json.dumps(process, ensure_ascii=False)}


def run(profile, files):
    return dispatch("/api/pilot-batch", {"profile": profile, "files": files})


class BatchPilotTests(unittest.TestCase):
    def test_batch_matches_single_pilot_and_official_import(self):
        profile = current(queue_risk={"failures": 1})["profile"]
        files = [item(name + ".json", p) for name, p in EXAMPLE_PROCESSES.items()]
        result = run(profile, files)
        self.assertEqual(result["scenario_count"], 3)
        self.assertEqual([r["status"] for r in result["rows"]], ["Готово", "Готово", "Без изменений"])
        with ZipFile(io.BytesIO(base64.b64decode(result["archive"]))) as archive:
            for row, (name, p) in zip(result["rows"], EXAMPLE_PROCESSES.items()):
                scenario = json.loads(archive.read(row["scenario_file"]))
                self.assertEqual(scenario, current(name, queue_risk={"failures": 1})["scenario"])
                checked = dispatch("/api/compare", {"process": p, "scenario": scenario})
                self.assertAlmostEqual(row["after"], checked["to_be"]["cycle_minutes"])
                self.assertAlmostEqual(row["saving_rub"], checked["delta"]["gross_labor_saving_rub_per_month"])
        self.assertEqual(run(profile, files)["archive"], result["archive"])

    def test_duplicate_and_invalid_files_are_accounted_for(self):
        raw = item("../=one.json", EXAMPLE_PROCESSES["P002"])
        files = [raw, {"name": "=copy", "text": raw["text"]}, {"name": "broken", "text": "{"},
                 {"name": "invalid", "text": "null"}, {"name": "repeat-broken", "text": "{"}]
        with patch.object(pilot_batch, "calculate", wraps=pilot_batch.calculate) as evaluate:
            result = run(current()["profile"], files)
            self.assertEqual(evaluate.call_count, 2)
        rows = result["rows"]
        self.assertEqual((len(rows), result["scenario_count"]), (5, 1))
        self.assertEqual((rows[1]["duplicate_of"], rows[4]["duplicate_of"]), (1, 3))
        self.assertEqual(rows[1]["scenario_file"], rows[0]["scenario_file"])
        self.assertTrue(all(r["error"] for r in rows[2:]))
        with ZipFile(io.BytesIO(base64.b64decode(result["archive"]))) as archive:
            self.assertEqual(archive.namelist(), ["summary.csv", "scenarios/001.json"])
            table = list(csv.reader(io.StringIO(archive.read("summary.csv").decode("utf-8-sig")), delimiter=";"))
            self.assertEqual(table[2][0], "'=copy")
            self.assertEqual(len(table), 6)

    def test_local_costs_and_bounds_follow_matching_routes(self):
        source = EXAMPLE_PROCESSES["P002"]
        params = dict(mode="budget", value=5, efforts={"s1": 5, "s2": 3, "s3": 2, "s4": 10},
                      queue_risk={"bounds": {"s4": {"high": 12}}})
        profile = current(**params)["profile"]
        yearly = {**source, "monthly_volume": source["monthly_volume"] * 2}
        changed = deepcopy(source)
        changed["steps"][0]["role"] += " другой смены"
        result = run(profile, [item("baseline", source), item("new volume", yearly), item("new role", changed),
                               item("other", EXAMPLE_PROCESSES["P001"])])
        one, two, new, other = result["rows"]
        self.assertEqual(result["scenario_count"], 2)
        self.assertAlmostEqual(two["labor_hours"], 2 * one["labor_hours"])
        self.assertTrue(all("другому маршруту" in r["error"] for r in (new, other)))
        del profile["route"]
        with self.assertRaises(InputError):
            run(profile, [item("original", source)])

    def test_upper_limits_and_unreachable_target(self):
        files = [item("short", EXAMPLE_PROCESSES["P003"])]
        profile = current()["profile"]
        row, = run({**profile, "value": 30, "queue_risk": {"failures": 30}}, files)["rows"]
        self.assertEqual(row["status"], "Без изменений")
        row, = run({**profile, "mode": "target", "value": 999}, files)["rows"]
        self.assertEqual(row["status"], "Цель выше предела")
        for bad in (None, {}, {**profile, "value": True}, {**profile, "version": True}, {**profile, "mode": "typo"}):
            with self.assertRaises(InputError):
                run(bad, files)
        for group in ([], files * 51):
            with self.assertRaises(InputError):
                run(profile, group)
