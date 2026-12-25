"""Run the baseline and one-factor-at-a-time sweeps on the evaluation seeds. Writes results/raw/runs.csv
(one row per run). RDB parameters come from results/tuning/frozen.json (tuning seeds 5000-5039);
evaluation seeds are 0..seeds-1 and never overlap the tuning seeds."""
import argparse
import csv
import json
import os
import platform
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rendersched.config import Config
from rendersched.metrics import run_one
from rendersched.schedulers import EXTRA_GRID, RDB_NAMES, SCHEDULERS

LEGACY = [k for k in SCHEDULERS if k not in EXTRA_GRID and k not in RDB_NAMES]
NEW = ["RDB", "EDF-COST"]
GRID_SWEEPS = {"baseline", "deadline_mult", "deadline_mode", "gpu_price_mult"}
FLEET_SCALES = [2, 4]
FLEET_SEEDS = 30
FLEET_EXTRA = ["RDB", "RDB-A", "RDB-noRes", "EDF-COST", "SJF-COST"]
BUDGETS = [0.80, 0.85, 0.95, 1.0]
LEASES = [900.0, 14400.0]
HELDOUT_BASE = 10000

SWEEPS = {
    "load": [0.6, 0.7, 0.85, 0.95, 1.05],
    "fail_mult": [0.0, 1.0, 2.0, 4.0, 8.0],
    "est_sigma": [0.0, 0.25, 0.5, 1.0, 1.5],
    "license_seats": [2, 3, 4, 6, 12],
    "gpu_price_mult": [0.5, 1.0, 2.0, 4.0],
    "deadline_mult": [0.5, 1.0, 2.0, 4.0],
    "skew": ["balanced", "base", "extreme"],
    "deadline_mode": ["scene"],
}
SKEW = {"balanced": (0.2, 0.2, 0.2, 0.2, 0.2), "base": Config().user_shares,
        "extreme": (0.70, 0.10, 0.10, 0.05, 0.05)}
COST_ABL = [(1.0, 0.0), (1.25, 0.0), (1.25, 1.0), (1.25, 2.0), (2.0, 1.0)]


def frozen():
    f = json.load(open(ROOT / "results" / "tuning" / "frozen.json"))
    return dict(f["params"], rdb_budget_ratio=f["budget_ratio"])


def base(fz):
    return Config().with_(**fz)


def scaled(k, fz):
    b = base(fz)
    return b.with_(n_jobs=b.n_jobs * k, fleet=tuple((c, n * k) for c, n in b.fleet),
                   license_seats=b.license_seats * k)


def scenarios(fz):
    out = [("baseline", "base", base(fz))]
    for k, vals in SWEEPS.items():
        for v in vals:
            cfg = base(fz).with_(user_shares=SKEW[v]) if k == "skew" else base(fz).with_(**{k: v})
            out.append((k, str(v), cfg))
    for k in FLEET_SCALES:
        out.append(("fleet_scale", str(k), scaled(k, fz)))
    return out


def task(a):
    scen, val, cfg, sched, seed = a
    r = run_one(seed, cfg, sched)
    return dict(sweep=scen, value=val, sched=sched, seed=seed, **r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=100)
    ap.add_argument("--out", default=str(ROOT / "results" / "raw"))
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    a = ap.parse_args()
    fz = frozen()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    jobs = []
    for scen, val, cfg in scenarios(fz):
        if scen == "fleet_scale":
            names, nseeds = LEGACY, min(a.seeds, FLEET_SEEDS)
        elif scen == "baseline":
            names, nseeds = LEGACY + EXTRA_GRID + ["RDB"], a.seeds
        else:
            names = LEGACY + (EXTRA_GRID if scen in GRID_SWEEPS else ["EDF-COST"]) + ["RDB"]
            nseeds = a.seeds
        for s in names:
            for seed in range(nseeds):
                jobs.append((scen, val, cfg, s, seed))
    # Held-out block: fresh seeds that no earlier analysis, design step or tuning run has used.
    ho = [HELDOUT_BASE + i for i in range(a.seeds)]
    ho_fleet = ho[:min(a.seeds, FLEET_SEEDS)]
    for s in LEGACY + EXTRA_GRID + RDB_NAMES:
        for seed in ho:
            jobs.append(("heldout", "base", base(fz), s, seed))
    for b in BUDGETS:
        cfg = base(fz).with_(rdb_budget_ratio=b)
        for seed in ho:
            jobs.append(("heldout_budget", str(b), cfg, "RDB", seed))
    for W in LEASES:
        cfg = base(fz).with_(lease_s=W)
        for s in LEGACY + ["EDF-COST", "RDB", "RDB-W", "RDB-A"]:
            for seed in ho:
                jobs.append(("heldout_lease", str(int(W)), cfg, s, seed))
    for k in FLEET_SCALES:
        for s in LEGACY + FLEET_EXTRA:
            for seed in ho_fleet:
                jobs.append(("heldout_fleet", str(k), scaled(k, fz), s, seed))
    if not a.quick:
        for tau, theta in COST_ABL:
            cfg = base(fz).with_(cost_tau=tau, cost_theta=theta)
            for seed in range(a.seeds):
                jobs.append(("cost_params", f"tau={tau},theta={theta}", cfg, "COST", seed))
    t0 = time.time()
    with Pool(a.procs) as p:
        rows = p.map(task, sorted(jobs, key=lambda j: j[0] not in ("fleet_scale", "heldout_fleet")), chunksize=4)
    rows.sort(key=lambda r: (r["sweep"], r["value"], r["sched"], r["seed"]))
    with open(out / "runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    import numpy
    with open(out / "run_info.json", "w") as f:
        json.dump(dict(runs=len(rows), seeds=a.seeds, seconds=round(time.time() - t0, 1),
                       python=platform.python_version(), numpy=numpy.__version__,
                       platform=platform.platform(), cpus=os.cpu_count(), rdb_frozen=fz,
                       eval_seeds=[0, a.seeds - 1], heldout_seeds=[HELDOUT_BASE, HELDOUT_BASE + a.seeds - 1], tuning_seeds=[5000, 5039],
                       default_config=base(fz).__dict__, quick=a.quick), f, indent=1, default=str)
    print(f"{len(rows)} runs in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
