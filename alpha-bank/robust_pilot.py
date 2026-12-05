"""Exact pilot selection with a budget of adverse queue outcomes (Bertsimas–Sim)."""

from fractions import Fraction
from math import ceil, lcm
from typing import NamedTuple


class Option(NamedTuple):
    work: Fraction
    low: Fraction
    high: Fraction
    days: int = 0


def budget_subset(items, gains, budget, failures=0):
    # In descending loss order, only the first Γ selected items can lose their upside.
    order = range(len(items))
    if failures:
        order = sorted(order, key=lambda i: items[i].high - items[i].low, reverse=True)
    layers = [[None] * (budget + 1) for _ in range(failures + 1)]
    layers[0][0] = (0, 0, 0, 0)  # benefit, labour saving, negative stage count, selection mask
    for position, i in enumerate(order):
        row = items[i]
        if gains[i] == 0 or row.days > budget:
            continue
        bit = 1 << (len(items) - 1 - i)
        for used in range(min(position, failures), -1, -1):
            source = layers[used]
            destination = layers[min(used + 1, failures)]
            gain = gains[i] - (row.high - row.low) if used < failures else gains[i]
            for spend in range(budget, row.days - 1, -1):
                old = source[spend - row.days]
                if old is not None:
                    choice = (old[0] + gain, old[1] + row.work, old[2] - 1, old[3] | bit)
                    if destination[spend] is None or choice > destination[spend]:
                        destination[spend] = choice
    _, _, _, _, mask = max((s[0], s[1], -cost, s[2], s[3]) for layer in layers
                           for cost, s in enumerate(layer) if s is not None)
    return [i for i in range(len(items)) if mask & (1 << (len(items) - 1 - i))]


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

    if mode == "budget" and failures + 1 < len(thresholds):
        gains = [o.work + o.high for o in items]
        choices = [budget_subset(items, gains, value, failures)]
    else:
        choices = []
        for z in thresholds:
            gains = [o.work + o.low + min(d, z) for o, d in zip(items, losses)]
            required = target + failures * z if mode == "target" else value
            choices.append(nominal_subset(items, gains, mode, required))

    best_key = None
    best_indices = []
    worst = set()
    for indices in choices:
        adverse = sorted((i for i in indices if losses[i]), key=losses.__getitem__, reverse=True)[:failures]
        actual = sum(items[i].work + items[i].high for i in indices) - sum(losses[i] for i in adverse)
        if actual == 0:
            indices, adverse = [], []
        meets = mode == "target" and actual >= target
        key = (meets, -len(indices) if meets else 0, actual, sum(items[i].work for i in indices),
               -sum(items[i].days for i in indices), -len(indices), sum(1 << (len(items) - 1 - i) for i in indices))
        if best_key is None or key > best_key:
            best_key, best_indices, worst = key, indices, set(adverse)
    return sorted(best_indices), worst
