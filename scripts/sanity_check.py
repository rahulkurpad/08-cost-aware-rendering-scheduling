"""Compare simulated mean waits with closed-form queueing results on a homogeneous, failure-free fleet.
Writes results/raw/sanity.csv (one row per seed) and results/raw/sanity_summary.csv."""
import argparse
import csv
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rendersched.analytic import mg1_fifo_wq, mg1_sjf_wq, mgc_fifo_wq_approx
from rendersched.config import Config
from rendersched.metrics import _data
from rendersched.sim import Sim

CASES = [("M/G/1 FIFO", "FIFO", 1, 0.5), ("M/G/1 FIFO", "FIFO", 1, 0.8), ("M/G/1 SJF", "SJF", 1, 0.5),
         ("M/G/1 SJF", "SJF", 1, 0.8), ("M/G/4 FIFO", "FIFO", 4, 0.5), ("M/G/4 FIFO", "FIFO", 4, 0.8)]


def cfg_for(c, rho, n):
    return Config(n_jobs=n, load=rho, fleet=(("CPU", c),), homog=True, batch_mean=1.0, license_frac=0.0,
                  fail_mult=0.0, est_sigma=0.0)


def one(a):
    label, sched, c, rho, seed, n = a
    hosts, scenes = _data()
    sim = Sim(seed, cfg_for(c, rho, n), sched, hosts, scenes).run()
    J = sim.jobs
    s = np.array([j.work for j in J])
    arr = np.array([j.arrival for j in J])
    lam = (len(J) - 1) / (arr.max() - arr.min())
    wait = np.array([j.finish - j.arrival - j.final_service for j in J])
    util = sum(w.busy_time for w in sim.workers) / (c * max(j.finish for j in J))
    if label.startswith("M/G/1 FIFO"):
        th = mg1_fifo_wq(lam, s)
    elif label.startswith("M/G/1 SJF"):
        th = mg1_sjf_wq(lam, s)
    else:
        th = mgc_fifo_wq_approx(lam, s, c)
    return dict(case=label, rho=rho, c=c, seed=seed, rho_hat=lam * s.mean() / c, util=util,
                sim_wait=float(wait.mean()), theory_wait=float(th))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=40)
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--out", default=str(ROOT / "results" / "raw"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tasks = [(l, s, c, r, seed, a.n) for (l, s, c, r) in CASES for seed in range(a.seeds)]
    with Pool(os.cpu_count()) as p:
        rows = p.map(one, tasks, chunksize=4)
    with open(out / "sanity.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    from rendersched.stats import boot_ci
    with open(out / "sanity_summary.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case", "c", "rho", "n_seeds", "rho_hat", "util", "sim_wait_s", "sim_lo", "sim_hi", "theory_wait_s",
                    "ratio", "ratio_lo", "ratio_hi"])
        for (l, s, c, r) in CASES:
            rs = [x for x in rows if x["case"] == l and x["rho"] == r]
            sw = np.array([x["sim_wait"] for x in rs])
            tw = np.array([x["theory_wait"] for x in rs])
            m, lo, hi = boot_ci(sw, seed=5)
            q, qlo, qhi = boot_ci(sw / tw, seed=6)
            w.writerow([l, c, r, len(rs), f"{np.mean([x['rho_hat'] for x in rs]):.3f}",
                        f"{np.mean([x['util'] for x in rs]):.3f}", f"{m:.1f}", f"{lo:.1f}", f"{hi:.1f}",
                        f"{tw.mean():.1f}", f"{q:.3f}", f"{qlo:.3f}", f"{qhi:.3f}"])
    print(open(out / "sanity_summary.csv").read())


if __name__ == "__main__":
    main()
