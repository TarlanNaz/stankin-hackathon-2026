"""Compare exact budgeted pilot selection against direct enumeration on identical input."""

from itertools import combinations
from pathlib import Path
from statistics import median
import random
import sys
import timeit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from robust_pilot import Option, budget_subset, solve


def offers(count):
    rng = random.Random(160612)
    result = []
    for _ in range(count):
        low = rng.randrange(9)
        result.append(Option(rng.randrange(20), low, low + rng.randrange(1, 50), rng.randrange(10, 55)))
    return result


def score(chosen, gamma):
    deviations = sorted((o.high - o.low for o in chosen), reverse=True)
    return sum(o.work + o.high for o in chosen) - sum(deviations[:gamma])


def exhaustive(items, budget, gamma):
    return max(score(chosen, gamma) for size in range(len(items) + 1)
               for chosen in combinations(items, size) if sum(o.days for o in chosen) <= budget)


def by_threshold(items, budget, gamma):
    losses = sorted((o.high - o.low for o in items), reverse=True)
    best = 0
    for z in {0, *losses[gamma:]}:
        gains = [o.work + o.low + min(o.high - o.low, z) for o in items]
        indices = budget_subset(items, gains, budget)
        best = max(best, sum(gains[i] for i in indices) - gamma * z)
    return best


def dynamic(items, budget, gamma):
    indices, adverse = solve(items, "budget", budget, gamma)
    return sum(items[i].work + (items[i].low if i in adverse else items[i].high) for i in indices)


def millis(fn, repeats):
    return round(median(timeit.repeat(fn, number=repeats, repeat=7)) * 1000 / repeats, 3)


if __name__ == "__main__":
    sample, larger = offers(12), offers(30)
    budget, gamma = 120, 2
    exact = lambda: dynamic(sample, budget, gamma)
    brute = lambda: exhaustive(sample, budget, gamma)
    thresholds = lambda: by_threshold(sample, budget, gamma)
    assert exact() == brute() == thresholds()
    print("12 stages, 120 days, 2 adverse queues: gain", exact(), "min;",
          "enumeration", millis(brute, 5), "ms; thresholds", millis(thresholds, 8), "ms; adaptive", millis(exact, 10), "ms")
    full = lambda: dynamic(larger, 365, 3)
    full_thresholds = lambda: by_threshold(larger, 365, 3)
    assert full() == full_thresholds()
    print("30 stages, 365 days, 3 adverse queues: gain", full(), "min;",
          "thresholds", millis(full_thresholds, 3), "ms; adaptive", millis(full, 8), "ms")
