import math

Z95 = 1.96
GAIN_PP = 0.10
P95_LIMIT_MS = {"R3": 1000, "R4": 2000}


def wilson(k, n, z=Z95):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return center - half, center + half


def percentile(values, q):
    s = sorted(values)
    return s[max(0, math.ceil(q / 100 * len(s)) - 1)]


def summarize(ranks):
    n = len(ranks)
    return {"n": n, "k1": sum(r <= 1 for r in ranks), "k3": sum(r <= 3 for r in ranks),
            "mrr": sum(1 / r for r in ranks) / n if n else 0.0}


def recall3(stat):
    return stat["k3"] / stat["n"] if stat["n"] else 0.0


def decide(low_stats, p95_ms):
    base = low_stats["R0"]
    base_lo, base_hi = wilson(base["k3"], base["n"])
    details = {}
    for name, limit in P95_LIMIT_MS.items():
        s = low_stats[name]
        lo, hi = wilson(s["k3"], s["n"])
        details[name] = {
            "gain": recall3(s) - recall3(base),
            "gain_ok": recall3(s) - recall3(base) >= GAIN_PP - 1e-12,
            "ci_ok": lo > base_hi,
            "latency_ok": p95_ms[name] < limit,
            "ci": (lo, hi), "p95_ms": p95_ms[name], "limit_ms": limit,
        }
        details[name]["pass"] = details[name]["gain_ok"] and details[name]["ci_ok"] and details[name]["latency_ok"]
    chosen = next((n for n in ("R3", "R4") if details[n]["pass"]), "R0")
    return {"chosen": chosen, "base_ci": (base_lo, base_hi), "details": details}
