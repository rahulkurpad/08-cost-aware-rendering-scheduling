"""Calibrate the simulator's fixed overhead and CPU/GPU interference from the calibration renders.

Calibration set: results/real_renders/renders.csv only (54 renders from the earlier revision).
The validation renders in results/interference/ are never read here.

Rules, fixed before the validation renders were taken:
  overhead: per scene and setting, the intercept of the line through the mean times at the two
            sample counts; the CPU overhead is the median intercept over the six CPU cells
            (2, 4 and 8 threads, two scenes), the GPU overhead the median over the two Metal cells.
            Negative intercepts would be clipped to 0 (none occur).
  interference: in the co-run block (Metal and 8-thread CPU rendering bmw27 at 64 samples
            together), the CPU factor is the mean co-run CPU time over the mean solo CPU8 time
            at 64 samples, and the GPU factor likewise for Metal.
  per-sample slope: kept per cell so that validate_calibration.py can predict the middle
            sample count from the line.
Writes results/calibration/calibration.json.
"""
import csv
import json
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "results" / "real_renders" / "renders.csv"


def load(path=SRC):
    return list(csv.DictReader(open(path)))


def fit(rows):
    cells = {}
    for r in rows:
        if r["block"] != "solo":
            continue
        key = (r["scene"], f"{r['device']}{r['threads']}" if r["device"] == "CPU" else "METAL")
        cells.setdefault(key, {}).setdefault(int(r["samples"]), []).append(float(r["render_s"]))
    lines = {}
    for (sc, se), by_s in sorted(cells.items()):
        lo, hi = sorted(by_s)
        tl, th = st.mean(by_s[lo]), st.mean(by_s[hi])
        slope = (th - tl) / (hi - lo)
        lines[f"{sc}/{se}"] = dict(scene=sc, setting=se, s_lo=lo, s_hi=hi, t_lo=tl, t_hi=th, slope=slope,
                                   intercept=max(tl - slope * lo, 0.0))
    cpu = [v["intercept"] for v in lines.values() if v["setting"].startswith("CPU")]
    gpu = [v["intercept"] for v in lines.values() if v["setting"] == "METAL"]
    co = {}
    for r in rows:
        if r["block"] == "corun":
            co.setdefault(r["device"], []).append(float(r["render_s"]))
    solo = {d: [float(r["render_s"]) for r in rows if r["block"] == "solo" and r["scene"] == "bmw27"
                and r["device"] == d and r["threads"] == "8" and r["samples"] == "64"] for d in ("CPU", "METAL")}
    f_cpu = st.mean(co["CPU"]) / st.mean(solo["CPU"])
    f_gpu = st.mean(co["METAL"]) / st.mean(solo["METAL"])
    return dict(source=str(SRC.relative_to(ROOT)), n_renders=len(rows),
                overhead_cpu_s=st.median(cpu), overhead_gpu_s=st.median(gpu),
                overhead_cpu_cells=cpu, overhead_gpu_cells=gpu,
                interf_cpu=f_cpu, interf_gpu=f_gpu, lines=lines,
                rules="median intercept per device class; co-run/solo mean ratio at bmw27 64 samples")


def main():
    cal = fit(load())
    out = ROOT / "results" / "calibration"
    out.mkdir(parents=True, exist_ok=True)
    json.dump(cal, open(out / "calibration.json", "w"), indent=1)
    print({k: round(v, 4) for k, v in cal.items() if isinstance(v, float)})


if __name__ == "__main__":
    main()
