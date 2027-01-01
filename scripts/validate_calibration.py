"""Check the calibrated timing model against the validation renders (results/interference/), which
were taken after the calibration was fixed and were not used to fit it.

Predictions, all from results/calibration/calibration.json:
  mid      t(S_mid) / t(S_hi) for one worker alone, from the calibration line of that scene and
           setting (intercept + slope * S); the ratio is taken within the validation session so the
           different host load of the two sessions cancels to first order
  pair     slowdown of each member of a GPU + one CPU worker co-run over its same-session solo time:
           interf_cpu for the CPU member, interf_gpu for the GPU member (bmw27 with 8 CPU threads
           repeats the calibration condition; classroom and the 4-thread CPU worker are new)
  multi    GPU + two CPU workers, and two or three CPU workers without the GPU: the simulator's model
           has only pairwise CPU-GPU interference and independent CPU workers, so it predicts
           interf_cpu / interf_gpu for the first and 1.0 for the CPU-only groups
Writes results/calibration/validation.csv and validation.json.
"""
import csv
import json
import math
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAL = ROOT / "results" / "calibration" / "calibration.json"
VAL = ROOT / "results" / "interference" / "renders.csv"


def setting(r):
    return "METAL" if r["device"] == "METAL" else f"CPU{r['threads']}"


def main():
    cal = json.load(open(CAL))
    rows = list(csv.DictReader(open(VAL)))
    solo = {}
    for r in rows:
        if r["group"].startswith("solo-"):
            solo.setdefault((r["scene"], setting(r)), []).append(float(r["render_s"]))
    out = []

    def add(kind, cond, scene, member, pred, vals):
        m = st.mean(vals)
        out.append(dict(kind=kind, condition=cond, scene=scene, member=member, n=len(vals), predicted=pred,
                        measured=m, measured_min=min(vals), measured_max=max(vals),
                        log_error=math.log(m / pred)))

    for r_scene in ("bmw27", "classroom"):
        for se in ("CPU4", "CPU8", "METAL"):
            line = cal["lines"][f"{r_scene}/{se}"]
            mids = [float(r["render_s"]) for r in rows if r["group"] == f"mid-{se}" and r["scene"] == r_scene]
            s_mid = int(next(r["samples"] for r in rows if r["group"] == f"mid-{se}" and r["scene"] == r_scene))
            pred = (line["intercept"] + line["slope"] * s_mid) / (line["intercept"] + line["slope"] * line["s_hi"])
            hi = st.mean(solo[(r_scene, se)])
            add("mid", f"{se} at {s_mid} of {line['s_hi']} samples", r_scene, se, pred, [v / hi for v in mids])
            # the proportional model of the simulator predicts S_mid / S_hi
            add("mid-proportional", f"{se} at {s_mid} of {line['s_hi']} samples", r_scene, se, s_mid / line["s_hi"],
                [v / hi for v in mids])
    groups = {"METAL+CPU8": ("pair", {"METAL": cal["interf_gpu"], "CPU8": cal["interf_cpu"]}),
              "METAL+CPU4": ("pair", {"METAL": cal["interf_gpu"], "CPU4": cal["interf_cpu"]}),
              "METAL+2xCPU4": ("multi", {"METAL": cal["interf_gpu"], "CPU4": cal["interf_cpu"]}),
              "2xCPU4": ("multi", {"CPU4": 1.0}),
              "3xCPU4": ("multi", {"CPU4": 1.0})}
    for g, (kind, preds) in groups.items():
        for sc in ("bmw27", "classroom"):
            for se, pred in preds.items():
                ref = st.mean(solo[(sc, se)])
                vals = [float(r["render_s"]) / ref for r in rows if r["group"] == g and r["scene"] == sc
                        and setting(r) == se]
                add(kind, g, sc, se, pred, vals)
    dst = ROOT / "results" / "calibration"
    with open(dst / "validation.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    summ = {}
    for kind in ("mid", "mid-proportional", "pair", "multi"):
        e = [abs(o["log_error"]) for o in out if o["kind"] == kind]
        summ[kind] = dict(n=len(e), median_abs_log_error=st.median(e), max_abs_log_error=max(e))
    loads = [float(r["load1_before"]) for r in rows]
    env = json.load(open(ROOT / "results" / "interference" / "env.json"))
    # noise floor: spread of the three same-session solo repeats, against the size of the effects tested
    sd = [st.stdev([math.log(v) for v in vs]) for vs in solo.values()]
    json.dump(dict(summary=summ, rows=out, load_min=min(loads), load_max=max(loads), load_median=st.median(loads),
                   solo_logsd_median=st.median(sd), solo_logsd_max=max(sd),
                   solo_ratio_max=max(max(vs) / min(vs) for vs in solo.values()),
                   effect_logsize_cpu=math.log(cal["interf_cpu"]), effect_logsize_gpu=math.log(cal["interf_gpu"]),
                   renders=len(rows), minutes=env["minutes"]), open(dst / "validation.json", "w"), indent=1)
    for o in out:
        print(f"{o['kind']:16s} {o['condition']:28s} {o['scene']:9s} {o['member']:5s} pred {o['predicted']:.3f} "
              f"meas {o['measured']:.3f} [{o['measured_min']:.2f},{o['measured_max']:.2f}]")
    print(json.dumps(summ, indent=1))


if __name__ == "__main__":
    main()
