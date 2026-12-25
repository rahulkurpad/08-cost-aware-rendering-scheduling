"""Pilot on seeds 9000 to 9005 (disjoint from evaluation seeds), used while choosing workload parameters.

Usage: python scripts/pilot.py [key=value ...] [--log results/pilot/pilot_log.txt]
Each invocation appends its configuration overrides and results to the log, so a series of
pilot runs keeps its record. The log committed with the artifact is a re-run of the final
code on the pilot seeds; the console output of the original pilot runs was not saved.
"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rendersched.config import Config
from rendersched.metrics import run_one
from rendersched.schedulers import ALIASES, SCHEDULERS

args = sys.argv[1:]
log = ROOT / "results" / "pilot" / "pilot_log.txt"
if "--log" in args:
    i = args.index("--log")
    log = Path(args[i + 1])
    del args[i:i + 2]
cfg = Config()
for kv in args:
    k, v = kv.split("=")
    cfg = cfg.with_(**{k: type(getattr(cfg, k))(v)})
seeds = range(9000, 9006)
lines = [f"overrides={args or 'none'} seeds=9000..9005 load={cfg.load} deadline_f=[{cfg.deadline_f_lo},{cfg.deadline_f_hi}] base_s={cfg.deadline_base_s}"]
for s in ALIASES:
    t = time.time()
    rs = [run_one(sd, cfg, s) for sd in seeds]
    m = {k: np.mean([r[k] for r in rs]) for k in rs[0]}
    lines.append(f"{s:10s} cost/job={m['cost_per_job']:.3f} wait={m['mean_wait']/60:7.1f}m p95={m['p95_wait']/60:7.1f}m "
                 f"dl={m['deadline_ok']:.3f} starv={m['starved']:.3f} jain={m['jain_bsd']:.3f} util={m['util']:.2f} "
                 f"seat={m['seat_util']:.2f} fails={m['failures']:.0f} waste={m['wasted_frac']:.3f} t={time.time()-t:.1f}s")
text = "\n".join(lines) + "\n"
print(text, end="")
log.parent.mkdir(parents=True, exist_ok=True)
with open(log, "a") as f:
    f.write(text + "\n")
