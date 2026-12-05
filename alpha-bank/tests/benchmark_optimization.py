"""Reproduce the example gains and compare scenario assembly with its previous two passes."""

import json
import statistics
import sys
import timeit
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(APP.parent), str(APP)]

from app.server import EXAMPLE_PROCESSES, dispatch
from process_model import compare
from recommendations.recommendations import analyze_process
from scenario_adapter import scenario_from_selection


def two_passes(process, selected):
    compare(process)
    scenario = scenario_from_selection(process, analyze_process(process), selected)
    return compare(process, scenario)


def compare_timings(old, current):
    assert old() == current()
    timings = [[], []]
    for trial in range(9):
        for index in ((0, 1) if trial % 2 == 0 else (1, 0)):
            fn = (old, current)[index]
            timings[index].append(timeit.timeit(fn, number=100) * 10_000)
    return [round(statistics.median(samples)) for samples in timings]


def main():
    for name, process in EXAMPLE_PROCESSES.items():
        plan = dispatch("/api/pilot", {"process": process, "mode": "limit", "objective": "cycle", "value": len(process["steps"])})
        chosen = plan["selected"]
        payload = {"process": process, "selected": chosen}
        result = dispatch("/api/propose", payload)
        times = compare_timings(lambda: two_passes(process, chosen), lambda: dispatch("/api/propose", payload))
        print(name, "baseline_min", round(result["as_is"]["cycle_minutes"], 2), "scenario_min", round(result["to_be"]["cycle_minutes"], 2),
              "work_saved_min", round(result["delta"]["active_saved_per_case_min"], 2), "two_pass_us", times[0], "current_us", times[1])

    data = json.loads((APP / "demo/check-outcomes.json").read_text(encoding="utf-8"))
    study = dispatch("/api/check-order", {"profile": data})
    for sample, result in study["samples"].items():
        print(sample, "cases", result["cases"], "passed", result["passed"])
        for label, totals in result["plans"].items():
            print(" ", label, "calls", totals["calls"], "seconds", totals["duration_ms"] / 1000)


if __name__ == "__main__":
    main()
