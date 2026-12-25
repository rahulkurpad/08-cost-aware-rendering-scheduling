"""Tune RDB on tuning seeds only and freeze the result.

Seed split (fixed before any RDB evaluation run):
  tuning     5000-5039   this script only
  evaluation 0-99        run_experiments.py (12 machines); 0-29 for the larger fleets
  pilot      9000-9005   pilot.py (workload calibration, earlier revision)
Development probes while writing RDB used tuning seeds 5000-5003 only.

Objective, stated before the search: at the operator budget ratio b = 0.90, choose
(lambda0, kappa, k_factor) that maximize mean deadline success over the tuning seeds subject to a
mean spend ratio <= b; ties (within 0.002) go to the lower mean wait. Writes
results/tuning/tuning.csv and results/tuning/frozen.json, which run_experiments.py reads.
"""
import argparse
import csv
import itertools
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rendersched.config import Config
from rendersched.metrics import run_one

TUNE_SEEDS = list(range(5000, 5040))
BUDGET = 0.90
GRID = dict(rdb_lambda0=[0.5, 1.0, 2.0, 4.0, 8.0], rdb_kappa=[0.0, 0.05, 0.2, 0.5], rdb_k_factor=[1.0, 2.0, 4.0])
METRICS = ("deadline_ok", "spend_ratio", "cost_per_job", "mean_wait", "p99_wait")


def task(a):
    params, seed = a
    cfg = Config().with_(rdb_budget_ratio=BUDGET, **params)
    r = run_one(seed, cfg, "RDB")
    return params, seed, {k: r[k] for k in METRICS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default=str(ROOT / "results" / "tuning"))
    a = ap.parse_args()
    keys = list(GRID)
    combos = [dict(zip(keys, v)) for v in itertools.product(*GRID.values())]
    jobs = [(c, s) for c in combos for s in TUNE_SEEDS]
    with Pool(a.procs) as p:
        res = p.map(task, jobs, chunksize=4)
    agg = {}
    for params, seed, m in res:
        agg.setdefault(tuple(params.items()), []).append(m)
    rows = []
    for k, ms in agg.items():
        row = dict(k)
        for mname in METRICS:
            row[mname] = float(np.mean([m[mname] for m in ms]))
        row["n_seeds"] = len(ms)
        rows.append(row)
    rows.sort(key=lambda r: tuple(r[k] for k in keys))
    feas = [r for r in rows if r["spend_ratio"] <= BUDGET]
    pool = feas if feas else sorted(rows, key=lambda r: r["spend_ratio"])[:1]
    top = max(r["deadline_ok"] for r in pool)
    best = min((r for r in pool if r["deadline_ok"] >= top - 0.002), key=lambda r: r["mean_wait"])
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "tuning.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    frozen = dict(params={k: best[k] for k in keys}, budget_ratio=BUDGET, tuning_seeds=[TUNE_SEEDS[0], TUNE_SEEDS[-1]],
                  objective="max deadline_ok s.t. spend_ratio <= budget; ties within 0.002 to lower mean_wait",
                  feasible_configs=len(feas), configs=len(rows),
                  tuning_metrics={m: best[m] for m in METRICS})
    json.dump(frozen, open(out / "frozen.json", "w"), indent=1)
    print(json.dumps(frozen, indent=1))


if __name__ == "__main__":
    main()
