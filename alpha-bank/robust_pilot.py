"""Exact pilot selection with a budget of adverse queue outcomes (Bertsimas–Sim)."""

from fractions import Fraction
from math import ceil, lcm
from typing import NamedTuple


class Option(NamedTuple):
    work: Fraction
    low: Fraction
    high: Fraction
    days: int = 0


def budget_subset(items, gains, budget):
    # At exact spend b, retain benefit, labour saving and a deterministic selection mask.
    n = len(items)
    states = [None] * (budget + 1)
    states[0] = (0, 0, 0)
    for i, (row, gain) in enumerate(zip(items, gains)):
        if gain == 0:
            continue
        bit = 1 << (n - 1 - i)
        for spend in range(budget, row.days - 1, -1):
            old = states[spend - row.days]
            if old is not None:
                choice = (old[0] + gain, old[1] + row.work, old[2] | bit)
                if states[spend] is None or choice > states[spend]:
                    states[spend] = choice
    _, _, _, mask = max((s[0], s[1], -cost, s[2]) for cost, s in enumerate(states) if s is not None)
    return [i for i in range(n) if mask & (1 << (n - 1 - i))]


def nominal_subset(items, gains, mode, value):
    if mode == "budget":
        return budget_subset(items, gains, value)
    order = sorted((i for i in range(len(items)) if gains[i] > 0),
                   key=lambda i: (gains[i], items[i].work), reverse=True)
    if mode == "limit":
        return order[:value]
    total = 0
    for length, i in enumerate(order):
        if total >= value:
            return order[:length]
        total += gains[i]
    return order


def solve(options, mode, value, failures):
    """Return original option indices and the queues at their lower bound in one worst case."""
    scale = lcm(*(x.denominator for o in options for x in (o.work, o.low, o.high)))
    items = [Option(int(o.work * scale), int(o.low * scale), int(o.high * scale), o.days) for o in options]
    target = ceil(Fraction(str(value)) * scale) if mode == "target" else 0
    losses = [o.high - o.low for o in items]
    descending = sorted((d for d in losses if d > 0), reverse=True)
    if failures == 0:
        thresholds = [max(descending, default=0)]
    elif mode == "limit" and value <= failures:
        thresholds = [0]
    else:
        # A maximizing threshold is zero or the (Γ+1)-th largest selected deviation.
        thresholds = sorted({0, *descending[failures:]})

    best_key = None
    best_indices = []
    worst = set()
    for z in thresholds:
        gains = [o.work + o.low + min(d, z) for o, d in zip(items, losses)]
        required = target + failures * z if mode == "target" else value
        indices = nominal_subset(items, gains, mode, required)
        adverse = sorted((i for i in indices if losses[i]), key=losses.__getitem__, reverse=True)[:failures]
        actual = sum(items[i].work + items[i].high for i in indices) - sum(losses[i] for i in adverse)
        if actual == 0:
            indices, adverse = [], []
        meets = mode == "target" and actual >= target
        key = (meets, -len(indices) if meets else 0, actual, sum(items[i].work for i in indices),
               -sum(items[i].days for i in indices), sum(1 << (len(items) - 1 - i) for i in indices))
        if best_key is None or key > best_key:
            best_key, best_indices, worst = key, indices, set(adverse)
    return sorted(best_indices), worst
