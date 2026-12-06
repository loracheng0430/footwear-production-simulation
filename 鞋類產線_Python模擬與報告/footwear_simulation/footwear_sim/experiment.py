"""Run paired shop-floor experiments and export reproducible evidence."""
from argparse import ArgumentParser
from collections import Counter
from dataclasses import replace
from pathlib import Path
import csv
import json
from math import sqrt
from statistics import mean, stdev

from .model import HORIZON, MIX_SWITCH, STATIONS, Policy, make_orders, simulate

METRICS = ("throughput", "shift_on_time", "wip", "shift_prerelease")
DESIGNS = {
    "A": Policy("A", adaptive=True, delay=45),
    "B": Policy("B", 5, adaptive=True, delay=45),
    "C": Policy("C", adaptive=True, delay=0),
    "D": Policy("D", 5, adaptive=True, delay=0),
    "E": Policy("E", 5, adaptive=True, delay=0, lookahead=True),
    "E0": Policy("E0", 5, adaptive=True, delay=0, lookahead=True, use_wip_tiebreak=True),
}
CONTRASTS = {
    "B-A": {"B": 1, "A": -1},
    "D-C": {"D": 1, "C": -1},
    "C-A": {"C": 1, "A": -1},
    "D-B": {"D": 1, "B": -1},
    "(D-C)-(B-A)": {"D": 1, "C": -1, "B": -1, "A": 1},
    "E-D": {"E": 1, "D": -1},
    "E0-D": {"E0": 1, "D": -1},
}
SEED_START = 20_000
LOADS = (40, 44)
PATTERNS = ("uniform", "shift")


def estimate(values):
    center = mean(values)
    half_width = 1.96 * stdev(values) / sqrt(len(values))
    return {"mean": center, "low": center - half_width, "high": center + half_width}


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        out = csv.DictWriter(handle, fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)


def study(destination, reps=120):
    if reps < 2:
        raise ValueError("Use at least two paired replications.")
    destination.mkdir(parents=True, exist_ok=True)
    raw, probe_rows, decision_rows, trace_rows = [], [], [], []
    result = {}
    for lots in LOADS:
        result[str(lots)] = {}
        for pattern in PATTERNS:
            rates = {name: [] for name in DESIGNS}
            windows = {"early": (0, MIX_SWITCH), "late": (MIX_SWITCH, HORIZON)}
            probes = {window: {station: [] for station in STATIONS} for window in windows}
            sample = Counter()
            deferred_count = Counter()
            first_sample_defer = None
            for seed in range(SEED_START, SEED_START + reps):
                orders = make_orders("balanced", seed, lots, pattern)
                sample = Counter(o.family for o in orders)
                for name, policy in DESIGNS.items():
                    capture = name in ("E", "E0")
                    run = simulate(orders, policy, trace=capture)
                    row = {metric: getattr(run, metric) for metric in METRICS}
                    rates[name].append(row)
                    raw.append({"lots": lots, "pattern": pattern, "seed": seed, "policy": name, **row})
                    if capture:
                        deferred_count[name] += sum(d["decision"] == "defer" for d in run.decisions)
                        if seed == SEED_START:
                            trace_rows.extend({"lots": lots, "pattern": pattern, "policy": name, **e} for e in run.trace)
                            if name == "E0":
                                first_sample_defer = next((x for x in run.decisions if x["decision"] == "defer"), None)
                            for entry in run.decisions:
                                decision_rows.append({"lots": lots, "pattern": pattern, "policy": name, **entry})
                baseline = simulate(orders, Policy("probe-base"))
                for label, window in windows.items():
                    for i, station in enumerate(STATIONS):
                        multipliers = tuple(.9 if j == i else 1. for j in range(3))
                        policy = Policy("probe", speeds=multipliers, probe_window=window)
                        gain = simulate(orders, policy).throughput - baseline.throughput
                        probes[label][station].append(gain)
                        probe_rows.append({"lots": lots, "pattern": pattern, "seed": seed, "window": label,
                                           "station": station, "throughput_gain_pairs": gain})
            result[str(lots)][pattern] = {
                "mix": dict(sample),
                "probes": {window: {k: estimate(v) for k, v in stations.items()}
                           for window, stations in probes.items()},
                "policy": {name: {m: estimate([r[m] for r in rows]) for m in METRICS}
                           for name, rows in rates.items()},
                "contrasts": {
                    label: {m: estimate([
                        sum(coef * rates[name][i][m] for name, coef in terms.items())
                        for i in range(reps)
                    ]) for m in METRICS}
                    for label, terms in CONTRASTS.items()
                },
                "average_deferred": {p: deferred_count[p] / reps for p in ("E", "E0")},
                "first_sample_defer": first_sample_defer,
            }
    write_csv(destination / "runs.csv", raw)
    write_csv(destination / "bottleneck_probes.csv", probe_rows)
    write_csv(destination / "sample_event_trace.csv", trace_rows)
    write_csv(destination / "sample_release_decisions.csv", decision_rows)
    data = {"reps": reps, "seed_start": SEED_START, "conditions": result}
    (destination / "summary.json").write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    return data


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--reps", type=int, default=120)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    study(args.out, args.reps)


if __name__ == "__main__":
    main()
