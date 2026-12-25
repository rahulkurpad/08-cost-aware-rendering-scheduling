"""Measured Blender renders on the local machine (no simulation).

Pinned inputs (checked before any render; a mismatch stops the run):
  Blender 4.2.9 LTS, macOS arm64, from the official Blender release mirror
  bmw27 and classroom demo scenes from the Blender demo mirror

Design: 2 scenes x 4 machine settings (CPU with 2, 4 and 8 threads, and the Metal GPU)
x 2 sample counts (S and 4S) x 3 repeats, in an order shuffled with a fixed seed, then a
co-run block where a GPU render and an 8-thread CPU render of bmw27 run at the same time.
Writes results/real_renders/renders.csv and env.json. Blender and the scene files are not
stored in the repository; set BLENDER and SCENES (see README).

  BLENDER=/path/Blender.app/Contents/MacOS/Blender SCENES=/path/scenes \
      python scripts/real_renders.py [--pilot] [--out DIR]
"""
import argparse
import csv
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "scripts" / "render_job.py"
PINS = {
    "blender-4.2.9-macos-arm64.dmg": "955e17301e635610918b24b71c3f4f0f3fc7c60fcfa202656249360747bf48e5",
    "BMW27_2.blend.zip": "74f5dc6d718fc565e0ff50e355be7f8b1a58983cc9ae79775608d8905c269ee4",
    "classroom.zip": "0f0ecc58d45f12b2f4272a53e2d8e69135518e16e956b118f10c20d8dcfdf5e6",
}
SCENE_FILES = {"bmw27": "bmw27/bmw27_cpu.blend", "classroom": "classroom/classroom.blend"}
SAMPLES = {"bmw27": (16, 64), "classroom": (4, 16)}
SETTINGS = [("CPU", 2), ("CPU", 4), ("CPU", 8), ("METAL", 8)]
PERCENT = 50
REPEATS = 3
ORDER_SEED = 20261224
CORUN_REPEATS = 3


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def check_pins(downloads):
    seen = {}
    for name, want in PINS.items():
        p = Path(downloads) / name
        got = sha256(p) if p.exists() else None
        if got != want:
            sys.exit(f"pin mismatch for {name}: {got}")
        seen[name] = got
    return seen


def launch(blender, scene_path, device, threads, samples, out):
    cmd = [blender, "-b", str(scene_path), "--factory-startup", "-noaudio", "--python", str(DRIVER), "--",
           "--device", device, "--threads", str(threads), "--samples", str(samples),
           "--percent", str(PERCENT), "--out", out, "--seed", "0"]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True), time.perf_counter()


def collect(proc, t0):
    out, _ = proc.communicate()
    load_after = os.getloadavg()[0]
    wall = time.perf_counter() - t0
    line = [x for x in out.splitlines() if x.startswith("RENDER_JSON ")]
    if proc.returncode != 0 or not line:
        raise RuntimeError(out[-2000:])
    d = json.loads(line[-1][len("RENDER_JSON "):])
    d["process_s"] = wall
    d["load_after"] = load_after
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true", help="one render per scene and device, not recorded")
    ap.add_argument("--out", default=str(ROOT / "results" / "real_renders"))
    a = ap.parse_args()
    blender = os.environ["BLENDER"]
    scenes = Path(os.environ["SCENES"])
    pins = check_pins(os.environ.get("DOWNLOADS", scenes.parent))
    tmp = tempfile.mkdtemp(prefix="p08r-")
    if a.pilot:
        for sc in SCENE_FILES:
            for dev, th in [("CPU", 8), ("METAL", 8)]:
                d = collect(*launch(blender, scenes / SCENE_FILES[sc], dev, th, SAMPLES[sc][0], f"{tmp}/p"))
                print(sc, dev, round(d["render_s"], 1), round(d["process_s"], 1))
        return
    plan = [(sc, dev, th, s, r) for sc in SCENE_FILES for dev, th in SETTINGS for s in SAMPLES[sc]
            for r in range(REPEATS)]
    random.Random(ORDER_SEED).shuffle(plan)
    rows = []
    for sc in SCENE_FILES:
        for dev in ("CPU", "METAL"):
            # Warm-up, discarded: the first Metal render compiles GPU kernels (about 145 s in the pilot).
            collect(*launch(blender, scenes / SCENE_FILES[sc], dev, 8, SAMPLES[sc][0], f"{tmp}/w"))
    t_start = time.time()
    load_start = round(os.getloadavg()[0], 2)
    for i, (sc, dev, th, s, r) in enumerate(plan):
        load_before = os.getloadavg()[0]
        d = collect(*launch(blender, scenes / SCENE_FILES[sc], dev, th, s, f"{tmp}/r{i}"))
        rows.append(dict(block="solo", order=i, scene=sc, device=dev, threads=th, samples=s, repeat=r,
                         render_s=round(d["render_s"], 3), process_s=round(d["process_s"], 3),
                         devices="|".join(d["devices"]), partner="",
                         load1_before=round(load_before, 2), load1_after=round(d["load_after"], 2)))
        print(f"{i + 1}/{len(plan)} {sc} {dev}{th} s={s} {d['render_s']:.1f}s", flush=True)
    s_bmw = SAMPLES["bmw27"][1]
    for r in range(CORUN_REPEATS):
        load_before = os.getloadavg()[0]
        pg = launch(blender, scenes / SCENE_FILES["bmw27"], "METAL", 8, s_bmw, f"{tmp}/cg{r}")
        pc = launch(blender, scenes / SCENE_FILES["bmw27"], "CPU", 8, s_bmw, f"{tmp}/cc{r}")
        dg, dc = collect(*pg), collect(*pc)
        for dev, d, other in (("METAL", dg, "CPU8"), ("CPU", dc, "METAL")):
            rows.append(dict(block="corun", order=len(rows), scene="bmw27", device=dev, threads=8, samples=s_bmw,
                             repeat=r, render_s=round(d["render_s"], 3), process_s=round(d["process_s"], 3),
                             devices="|".join(d["devices"]), partner=other,
                             load1_before=round(load_before, 2), load1_after=round(d["load_after"], 2)))
        print(f"corun {r}: metal {dg['render_s']:.1f}s cpu {dc['render_s']:.1f}s", flush=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "renders.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    hw = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string", "hw.ncpu", "hw.perflevel0.physicalcpu",
                         "hw.perflevel1.physicalcpu", "hw.memsize"], capture_output=True, text=True).stdout.split("\n")
    env = dict(blender_version=d["blender"], pins=pins, percent=PERCENT, res=[d["res_x"], d["res_y"]],
               samples=SAMPLES, settings=SETTINGS, repeats=REPEATS, order_seed=ORDER_SEED,
               corun_repeats=CORUN_REPEATS, cpu=hw[0], ncpu=hw[1], perf_cores=hw[2], eff_cores=hw[3],
               mem_bytes=hw[4], os=platform.platform(), power=subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout.split("\n")[0],
               load1_start=load_start, load1_end=round(os.getloadavg()[0], 2),
               started=t_start, minutes=round((time.time() - t_start) / 60, 1))
    json.dump(env, open(out / "env.json", "w"), indent=1)
    print(f"{len(rows)} renders in {env['minutes']} min")


if __name__ == "__main__":
    main()
