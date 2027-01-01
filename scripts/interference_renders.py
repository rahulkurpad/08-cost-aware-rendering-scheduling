"""Validation renders on one host: several Blender workers at once, and a third sample count.

This is the validation set for the calibration in scripts/calibrate.py, which uses only
results/real_renders/renders.csv. Nothing measured here feeds the simulator.

Same pinned Blender 4.2.9 and scenes as scripts/real_renders.py (hashes checked first).
Per scene, at the larger sample count S_hi (64 for bmw27, 16 for classroom), seven groups
of renders start together and are timed inside Blender:
  solo-CPU4, solo-CPU8, solo-METAL        one worker alone (same-session references)
  2xCPU4, 3xCPU4                          two and three 4-thread CPU workers (8 and 12 threads)
  METAL+CPU4, METAL+2xCPU4, METAL+CPU8    the GPU with one or two CPU workers
plus solo renders at the middle sample count S_mid (32 and 8) for CPU4, CPU8 and METAL, which
test the two-point overhead line fitted on the calibration renders. Three repeats; the order of
all (scene, group, repeat) units is shuffled with a fixed seed. Writes
results/interference/renders.csv and env.json. One host, one laptop: these are workers on one
machine, not a multi-machine farm.

  BLENDER=... SCENES=... DOWNLOADS=... python scripts/interference_renders.py [--out DIR]
"""
import argparse
import csv
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from real_renders import SCENE_FILES, check_pins, collect, launch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
S_HI = {"bmw27": 64, "classroom": 16}
S_MID = {"bmw27": 32, "classroom": 8}
GROUPS = {
    "solo-CPU4": [("CPU", 4)],
    "solo-CPU8": [("CPU", 8)],
    "solo-METAL": [("METAL", 8)],
    "2xCPU4": [("CPU", 4), ("CPU", 4)],
    "3xCPU4": [("CPU", 4), ("CPU", 4), ("CPU", 4)],
    "METAL+CPU4": [("METAL", 8), ("CPU", 4)],
    "METAL+2xCPU4": [("METAL", 8), ("CPU", 4), ("CPU", 4)],
    "METAL+CPU8": [("METAL", 8), ("CPU", 8)],
    "mid-CPU4": [("CPU", 4)],
    "mid-CPU8": [("CPU", 8)],
    "mid-METAL": [("METAL", 8)],
}
REPEATS = 3
ORDER_SEED = 20261229


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "results" / "interference"))
    a = ap.parse_args()
    blender = os.environ["BLENDER"]
    scenes = Path(os.environ["SCENES"])
    pins = check_pins(os.environ.get("DOWNLOADS", scenes.parent))
    tmp = tempfile.mkdtemp(prefix="p08i-")
    for sc in SCENE_FILES:
        for dev in ("CPU", "METAL"):
            collect(*launch(blender, scenes / SCENE_FILES[sc], dev, 8, S_MID[sc], f"{tmp}/w"))
    units = [(sc, g, r) for sc in SCENE_FILES for g in GROUPS for r in range(REPEATS)]
    random.Random(ORDER_SEED).shuffle(units)
    rows = []
    t_start = time.time()
    load_start = round(os.getloadavg()[0], 2)
    for i, (sc, g, r) in enumerate(units):
        s = S_MID[sc] if g.startswith("mid-") else S_HI[sc]
        load_before = os.getloadavg()[0]
        procs = [launch(blender, scenes / SCENE_FILES[sc], dev, th, s, f"{tmp}/u{i}_{k}")
                 for k, (dev, th) in enumerate(GROUPS[g])]
        outs = [collect(*p) for p in procs]
        for k, ((dev, th), d) in enumerate(zip(GROUPS[g], outs)):
            rows.append(dict(unit=i, scene=sc, group=g, member=k, device=dev, threads=th, samples=s, repeat=r,
                             n_workers=len(GROUPS[g]), render_s=round(d["render_s"], 3),
                             process_s=round(d["process_s"], 3), load1_before=round(load_before, 2),
                             load1_after=round(d["load_after"], 2)))
        print(f"{i + 1}/{len(units)} {sc} {g} r{r} " + " ".join(f"{d['render_s']:.1f}" for d in outs), flush=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "renders.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    hw = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string", "hw.ncpu", "hw.perflevel0.physicalcpu",
                         "hw.perflevel1.physicalcpu", "hw.memsize"], capture_output=True, text=True).stdout.split("\n")
    env = dict(blender_version=outs[0]["blender"], pins=pins, s_hi=S_HI, s_mid=S_MID, groups=GROUPS,
               repeats=REPEATS, order_seed=ORDER_SEED, cpu=hw[0], ncpu=hw[1], perf_cores=hw[2], eff_cores=hw[3],
               mem_bytes=hw[4], os=platform.platform(),
               power=subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout.split("\n")[0],
               load1_start=load_start, load1_end=round(os.getloadavg()[0], 2), started=t_start,
               minutes=round((time.time() - t_start) / 60, 1), units=len(units), renders=len(rows))
    json.dump(env, open(out / "env.json", "w"), indent=1)
    print(f"{len(rows)} renders in {env['minutes']} min")


if __name__ == "__main__":
    main()
