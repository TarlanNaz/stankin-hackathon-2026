"""Find exact short-circuit check orders on a histogram of fully observed outcomes."""

from process_model import InputError

MAX_CHECKS = 12
MAX_CASES = 1_000_000


def survivor_counts(outcomes, n):
    if not isinstance(outcomes, dict) or not outcomes:
        raise InputError("Нужны частоты полных исходов проверок.")
    size = 1 << n
    survivors = [0] * size
    for bits, count in outcomes.items():
        if not isinstance(bits, str) or len(bits) != n or set(bits) - {"0", "1"}:
            raise InputError("Каждый исход должен содержать по одному знаку 0 или 1 на проверку.")
        if type(count) is not int or count < 1:
            raise InputError("Частота исхода должна быть положительным целым числом.")
        survivors[int(bits[::-1], 2)] = count
    if sum(survivors) > MAX_CASES:
        raise InputError("В одной выборке допускается до миллиона заявок.")
    # Superset sums: survivors[S] counts rows passing every check in S.
    for i in range(n):
        bit = 1 << i
        for start in range(0, size, 2 * bit):
            for mask in range(start, start + bit):
                survivors[mask] += survivors[mask | bit]
    return survivors


def optimal_order(survivors, durations, *, by_time):
    full = len(survivors) - 1
    best = [(0, 0)] * (full + 1)
    next_check = [0] * (full + 1)
    for mask in range(full - 1, -1, -1):
        reached = survivors[mask]
        remaining = full ^ mask
        minimum = None
        while remaining:
            bit = remaining & -remaining
            i = bit.bit_length() - 1
            rest_first, rest_second = best[mask | bit]
            cost = reached * durations[i]
            score = (cost + rest_first, reached + rest_second) if by_time else (reached + rest_first, cost + rest_second)
            if minimum is None or score < minimum:
                minimum = score
                next_check[mask] = i
            remaining ^= bit
        best[mask] = minimum
    order = []
    mask = 0
    while mask != full:
        i = next_check[mask]
        order.append(i)
        mask |= 1 << i
    return order


def replay(order, survivors, durations):
    mask = calls = elapsed = 0
    reached = []
    for i in order:
        count = survivors[mask]
        reached.append(count)
        calls += count
        elapsed += count * durations[i]
        mask |= 1 << i
    return {"calls": calls, "duration_ms": elapsed, "reached": reached}


def analyze_checks(profile):
    if not isinstance(profile, dict):
        raise InputError("Передайте профиль проверок в формате JSON.")
    checks = profile.get("checks")
    if not isinstance(checks, list) or not 1 <= len(checks) <= MAX_CHECKS:
        raise InputError("В профиле должно быть от 1 до 12 проверок.")
    names, durations = [], []
    for check in checks:
        if not isinstance(check, dict):
            raise InputError("У каждой проверки должны быть название и длительность.")
        name, duration = check.get("name"), check.get("duration_ms")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or name.strip() in names:
            raise InputError("Названия проверок должны быть уникальными и содержать от 1 до 80 символов.")
        if type(duration) is not int or not 0 <= duration <= 86_400_000:
            raise InputError("Длительность проверки — целое число миллисекунд от нуля до одних суток.")
        names.append(name.strip())
        durations.append(duration)

    train = survivor_counts(profile.get("outcomes"), len(names))
    samples = {"train": train}
    if "holdout_outcomes" in profile:
        samples["holdout"] = survivor_counts(profile["holdout_outcomes"], len(names))
    orders = {"original": list(range(len(names))), "fewest": optimal_order(train, durations, by_time=False),
              "fastest": optimal_order(train, durations, by_time=True)}
    results = {}
    for label, survivors in samples.items():
        results[label] = {"cases": survivors[0], "passed": survivors[-1],
                          "plans": {k: replay(v, survivors, durations) for k, v in orders.items()}}
    return {"names": names, "orders": orders, "samples": results}
