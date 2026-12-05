"""Compare exact budgeted pilot selection against direct enumeration on identical input."""

from itertools import combinations
from pathlib import Path
from statistics import median
import random
import sys
import timeit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from robust_pilot import Option, solve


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
    assert exact() == brute()
    print("12 stages, 120 days, 2 adverse queues: gain", exact(), "min;",
          "enumeration", millis(brute, 5), "ms; threshold DP", millis(exact, 10), "ms")
    full = lambda: dynamic(larger, 365, 3)
    print("30 stages, 365 days, 3 adverse queues: gain", full(), "min; threshold DP", millis(full, 3), "ms")
