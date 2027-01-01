"""Tune RDB-SG and the parameterized baselines on tuning seeds only, with the grids and objectives in
results/v3/preregistration.json. Every tuned policy gets 60 configurations x 40 seeds, the budget
RDB had in the earlier revision. Writes results/v3/tuning_<policy>.csv and results/v3/frozen_v3.json,
which scripts/run_v3.py reads.

  python scripts/tune_v3.py [--procs N] [--seeds 40]
"""
import argparse
import csv
import itertools
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rendersched.config import Config
from rendersched.metrics import run_one
from rendersched.tuned import rdb_frozen

H = 3600.0
PRE = json.load(open(ROOT / "results" / "v3" / "preregistration.json"))
TUNE0 = PRE["seeds"]["tuning"][0]
BUDGET = 0.90
METRICS = ("deadline_ok", "spend_ratio", "cost_per_job", "mean_wait", "p99_wait", "max_wait", "starved")


def _h(v):
    return float("inf") if v == "inf" else float(v) * H


def grids():
    g = PRE["grids"]
    sg = g["RDB-SG"]
    out = {"RDB-SG": [dict(rdb_age_s=_h(a), rdb_guard_s=_h(gg), rdb_lambda0=float(l))
                      for a, gg, l in itertools.product(sg["rdb_age_s_h"], sg["rdb_guard_s_h"], sg["rdb_lambda0"])]}
    ec = g["EDF-COST"]
    cost = [dict(cost_tau=t, cost_theta=th) for t, th in itertools.product(ec["cost_tau"], ec["cost_theta"])]
    out["EDF-COST"] = cost
    out["COST"] = cost
    m = g["MATCH"]
    out["MATCH"] = [dict(rdb_lambda0=float(l), rdb_kappa=float(k), rdb_k_factor=float(kf))
                    for l, k, kf in itertools.product(m["rdb_lambda0"], m["rdb_kappa"], m["rdb_k_factor"])]
    return out


def task(a):
    pol, i, params, seed = a
    cfg = Config().with_(**rdb_frozen()).with_(**params)
    r = run_one(seed, cfg, pol)
    return pol, i, seed, {k: r[k] for k in METRICS}


def pick(pol, rows, rdb_dl):
    if pol == "RDB-SG":
        feas = [r for r in rows if r["spend_ratio"] <= BUDGET and r["deadline_ok"] >= rdb_dl - 0.010]
        if not feas:
            return max(rows, key=lambda r: (r["deadline_ok"], -r["p99_wait"])), 0
        lo = min(r["p99_wait"] for r in feas)
        return min((r for r in feas if r["p99_wait"] <= lo + 60.0), key=lambda r: (r["max_wait"], r["p99_wait"])), len(feas)
    feas = [r for r in rows if r["spend_ratio"] <= BUDGET]
    pool = feas if feas else sorted(rows, key=lambda r: r["spend_ratio"])[:1]
    top = max(r["deadline_ok"] for r in pool)
    return min((r for r in pool if r["deadline_ok"] >= top - 0.002), key=lambda r: r["mean_wait"]), len(feas)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--out", default=str(ROOT / "results" / "v3"))
    a = ap.parse_args()
    seeds = list(range(TUNE0, TUNE0 + a.seeds))
    G = grids()
    jobs = [(pol, i, p, s) for pol, ps in G.items() for i, p in enumerate(ps) for s in seeds]
    jobs.sort(key=lambda j: j[0] not in ("RDB-SG", "MATCH"))
    t0 = time.time()
    with Pool(a.procs) as p:
        res = p.map(task, jobs, chunksize=2)
    rdb_dl = json.load(open(ROOT / "results" / "tuning" / "frozen.json"))["tuning_metrics"]["deadline_ok"]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    frozen, info = {}, {}
    for pol, ps in G.items():
        rows = []
        for i, params in enumerate(ps):
            ms = [m for q, j, s, m in res if q == pol and j == i]
            row = dict(params)
            for k in METRICS:
                row[k] = float(np.mean([m[k] for m in ms]))
            row["n_seeds"] = len(ms)
            rows.append(row)
        best, nfeas = pick(pol, rows, rdb_dl)
        with open(out / f"tuning_{pol}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        frozen[pol] = {k: best[k] for k in ps[0]}
        info[pol] = dict(configs=len(rows), feasible=nfeas, tuning_metrics={k: best[k] for k in METRICS})
    doc = dict(params=frozen, info=info, tuning_seeds=[seeds[0], seeds[-1]], rdb_tuning_deadline_ok=rdb_dl,
               objectives=PRE["objectives"], seconds=round(time.time() - t0, 1), runs=len(jobs))
    json.dump(doc, open(out / "frozen_v3.json", "w"), indent=1)
    print(json.dumps(doc, indent=1))


if __name__ == "__main__":
    main()
