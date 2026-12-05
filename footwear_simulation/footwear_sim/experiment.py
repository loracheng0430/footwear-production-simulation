"""Paired scenario experiment. Only the Python standard library is required."""
from argparse import ArgumentParser
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
import csv
import json
from math import sqrt
from statistics import mean, stdev

from .model import MIXES, STATIONS, Policy, make_orders, simulate

# Two-sided approximate 95% interval for n>=40, using the normal critical value.
Z = 1.96
METRICS = ("on_time", "rush_on_time", "regular_on_time", "tardiness", "throughput",
           "wip", "prerelease", "setup")
COST = {"S3": (120_000, 18_000), "S4": (1_500_000, 105_000)}
SHIFT_COUNT, YEARS, DISCOUNT = 250, 5, .05


def summary(values):
    m = mean(values)
    half = Z * stdev(values) / sqrt(len(values))
    return {"mean": m, "low": m - half, "high": m + half}


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        w = csv.DictWriter(handle, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def calibrate(lots):
    rows = []
    for cap in (3, 5, 7, 9):
        results = [simulate(make_orders(mix, seed, lots), Policy("train", wip_cap=cap))
                   for mix in MIXES for seed in range(1000, 1030)]
        rows.append({"cap": cap, "tardiness": mean(r.tardiness for r in results),
                     "wip": mean(r.wip for r in results)})
    best = min(r["tardiness"] for r in rows)
    selected = min((r for r in rows if r["tardiness"] <= best + 1.),
                   key=lambda r: (r["wip"], r["cap"]))
    return selected["cap"], rows


def study(reps, destination, lots=50):
    cap, calibration = calibrate(lots)
    scenarios = (
        Policy("S0"),
        Policy("S1", wip_cap=cap),
        Policy("S2", wip_cap=cap, adaptive=True, delay=45),
        Policy("S3", wip_cap=cap, adaptive=True, delay=0),
        Policy("S4", wip_cap=cap, adaptive=True, delay=0,
               speeds=(1., .65, 1.), glue_setup=.70),
    )
    contrasts = {"S1-S0": ("S1", "S0"), "S2-S1": ("S2", "S1"),
                 "S3-S2": ("S3", "S2"), "S4-S3": ("S4", "S3")}
    rows, tests, windows = [], [], []
    for mix in MIXES:
        for seed in range(20_000, 20_000 + reps):
            orders = make_orders(mix, seed, lots)
            for p in scenarios:
                r = simulate(orders, p)
                rows.append({"mix": mix, "seed": seed, "policy": p.name,
                             **{m: getattr(r, m) for m in METRICS},
                             **{f"util_{s}": r.utilization[i] for i, s in enumerate(STATIONS)},
                             **{f"pairs_{f}": n for f, n in r.fill.items()}})
                if p.name == "S0":
                    windows.extend({"mix": mix, "seed": seed, "window": j + 1,
                                    **dict(zip(STATIONS, values))}
                                   for j, values in enumerate(r.windows))
                    for i, station in enumerate(STATIONS):
                        mult = tuple(.9 if j == i else 1. for j in range(len(STATIONS)))
                        changed = simulate(orders, replace(p, speeds=mult))
                        tests.append({"mix": mix, "seed": seed, "station": station,
                                      "throughput_gain": changed.throughput - r.throughput,
                                      "on_time_gain": changed.on_time - r.on_time})
    groups, keyed, probes, by_window = defaultdict(list), {}, defaultdict(list), defaultdict(list)
    for row in rows:
        groups[row["mix"], row["policy"]].append(row)
        keyed[row["mix"], row["seed"], row["policy"]] = row
    for row in tests:
        probes[row["mix"], row["station"]].append(row)
    for row in windows:
        by_window[row["mix"], row["window"]].append(row)
    metrics = {mix: {p.name: {m: summary([r[m] for r in groups[mix, p.name]])
                              for m in METRICS} for p in scenarios} for mix in MIXES}
    deltas, bottlenecks, utilization, finances, sensitivity = {}, {}, {}, [], []
    for mix in MIXES:
        deltas[mix] = {}
        for tag, (p, base) in contrasts.items():
            deltas[mix][tag] = {m: summary([keyed[mix, s, p][m] - keyed[mix, s, base][m]
                            for s in range(20_000, 20_000 + reps)]) for m in METRICS}
        bottlenecks[mix] = {st: {m: summary([r[m] for r in probes[mix, st]])
                                 for m in ("throughput_gain", "on_time_gain")} for st in STATIONS}
        utilization[mix] = [[mean(r[s] for r in by_window[mix, w]) for s in STATIONS] for w in range(1, 9)]
        annuity = DISCOUNT / (1 - (1 + DISCOUNT) ** (-YEARS))
        for p, option, comparator in (("S3", "reporting", "S2"), ("S4", "robot_increment", "S3")):
            capex, opex = COST[p]
            per_shift = (metrics[mix][p]["on_time"]["mean"] - metrics[mix][comparator]["on_time"]["mean"]) * lots
            annual_cost = capex * annuity + opex
            finances.append({"mix": mix, "option": option, "incremental_capex_ntd": capex,
                             "annualized_cost_ntd": annual_cost, "extra_on_time_lots_per_shift": per_shift,
                             "break_even_ntd_per_on_time_lot": annual_cost / (SHIFT_COUNT * per_shift) if per_shift > 0 else None})
        for factor in (0.55, 0.65, 0.80, 1.00):
            alternative = replace(scenarios[-1], speeds=(1., factor, 1.))
            paired = [simulate(make_orders(mix, seed, lots), alternative).on_time -
                      keyed[mix, seed, "S3"]["on_time"]
                      for seed in range(20_000, 20_000 + reps)]
            stats = summary(paired)
            sensitivity.append({"mix": mix, "robot_processing_multiplier": factor,
                                "on_time_gain": stats["mean"], "low": stats["low"], "high": stats["high"]})
    data = {"lots_per_shift": lots, "reps": reps, "holdout_seed_start": 20_000, "calibration_seeds": [1000, 1029],
            "cap": cap, "calibration": calibration, "metrics": metrics, "deltas": deltas,
            "bottlenecks": bottlenecks, "utilization": utilization, "finance": finances,
            "sensitivity": sensitivity}
    destination.mkdir(parents=True, exist_ok=True)
    write_csv(destination / "runs.csv", rows)
    write_csv(destination / "bottleneck_probes.csv", tests)
    write_csv(destination / "hourly_utilization.csv", windows)
    write_csv(destination / "investment.csv", finances)
    write_csv(destination / "robot_sensitivity.csv", sensitivity)
    write_csv(destination / "calibration.csv", calibration)
    (destination / "summary.json").write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    return data


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--reps", type=int, default=120, help="Held-out replications per mix (>=40).")
    parser.add_argument("--lots", type=int, default=50, choices=(30, 40, 50, 60), help="Batches arriving in one shift.")
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    if args.reps < 40:
        parser.error("--reps must be at least 40 for the approximate interval")
    data = study(args.reps, args.out, args.lots)
    print(f"Calibrated WIP cap: {data['cap']} lots. Held-out replications per mix: {args.reps}.")
    for mix, policies in data["metrics"].items():
        values = ", ".join(f"{p}={v['on_time']['mean']:.1%}" for p, v in policies.items())
        print(f"{mix:<9} {values}")


if __name__ == "__main__":
    main()
