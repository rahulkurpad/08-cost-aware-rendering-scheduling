"""Held-out evaluation of this revision on seeds 20000-20099 (results/v3/preregistration.json).

Blocks (all on the 12-machine baseline workload):
  main         every policy, busy-time billing; lease and always-on bills come from the same runs
  budget       hard budget at beta in {1.1, 1.25, 1.5, 2.0} x policy {reject, delay, degrade}
  calibration  timing truth in {overhead, interference, full, stress}; "plain" is the main block
Tuned parameters come from results/v3/frozen_v3.json (tuning seeds only). Writes
results/v3/runs.csv and results/v3/run_info.json.

  python scripts/run_v3.py [--seeds 100] [--procs N] [--out DIR]
"""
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
from rendersched.tuned import rdb_frozen, resolve, v3_frozen

PRE = json.load(open(ROOT / "results" / "v3" / "preregistration.json"))
HO0 = PRE["seeds"]["heldout_v3"][0]
MAIN = ["FIFO", "SJF", "DEADLINE", "FAIR", "COST", "COST-T", "EDF-COST", "EDF-COST-T", "MATCH-T", "RDB", "RDB-SG-T"]
BUDGET_POL = PRE["budget_grid"]["policies"]
CAL_POL = ["FIFO", "DEADLINE", "EDF-COST-T", "MATCH-T", "RDB", "RDB-SG-T", "RDB-SG-Cal-T"]


def calib():
    c = json.load(open(ROOT / "results" / "calibration" / "calibration.json"))
    ov = dict(overhead_cpu_s=c["overhead_cpu_s"], overhead_gpu_s=c["overhead_gpu_s"])
    it = dict(cohost=True, interf_cpu=c["interf_cpu"], interf_gpu=c["interf_gpu"])
    stress = dict(overhead_cpu_s=10 * c["overhead_cpu_s"], overhead_gpu_s=10 * c["overhead_gpu_s"], **it)
    return {"overhead": ov, "interference": it, "full": dict(ov, **it), "stress": stress}


def task(a):
    block, value, name, kw, seed, frozen = a
    base = Config().with_(**rdb_frozen()).with_(**kw)
    sched, cfg = resolve(name, base, frozen)
    r = run_one(seed, cfg, sched)
    return dict(block=block, value=value, sched=name, seed=seed, **r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=100)
    ap.add_argument("--procs", type=int, default=os.cpu_count())
    ap.add_argument("--out", default=str(ROOT / "results" / "v3"))
    a = ap.parse_args()
    frozen = v3_frozen()
    seeds = [HO0 + i for i in range(a.seeds)]
    jobs = []
    for s in MAIN:
        jobs += [("main", "busy", s, {}, sd, frozen) for sd in seeds]
    for b in PRE["budget_grid"]["budget_beta"]:
        for pol in PRE["budget_grid"]["budget_policy"]:
            for s in BUDGET_POL:
                jobs += [("budget", f"{b}/{pol}", s, dict(budget_beta=b, budget_policy=pol), sd, frozen) for sd in seeds]
    for truth, kw in calib().items():
        for s in CAL_POL:
            jobs += [("calibration", truth, s, kw, sd, frozen) for sd in seeds]
    jobs += [("calibration", "plain", "RDB-SG-Cal-T", {}, sd, frozen) for sd in seeds]
    t0 = time.time()
    with Pool(a.procs) as p:
        rows = p.map(task, sorted(jobs, key=lambda j: j[0] != "budget"), chunksize=2)
    rows.sort(key=lambda r: (r["block"], r["value"], r["sched"], r["seed"]))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    import numpy
    json.dump(dict(runs=len(rows), seeds=[seeds[0], seeds[-1]], seconds=round(time.time() - t0, 1),
                   python=platform.python_version(), numpy=numpy.__version__, platform=platform.platform(),
                   cpus=os.cpu_count(), frozen_v3=frozen, rdb_frozen=rdb_frozen(), calibration=calib()),
              open(out / "run_info.json", "w"), indent=1, default=str)
    print(f"{len(rows)} runs in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
