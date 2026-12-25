"""Extract per-host render-time profiles from the Blender Open Data snapshot (CC0).

Reads the JSON-lines dump and writes small derived tables. The raw dump is not
redistributed; only these tables and the snapshot SHA-256 are kept.

Only full-scene renders are used (schema v1 and v3, where the benchmark renders a
scene to completion). Schema v4 renders for a fixed 30 s and reports samples per
minute, so its seconds are not job runtimes; v4 is used only for a cross-check of
device-class speed ratios.
"""
import argparse, csv, json, math, statistics, sys
from collections import defaultdict
from pathlib import Path

GPU_TYPES = {"CUDA", "OPTIX", "OPENCL", "HIP", "METAL", "ONEAPI"}


def iter_full(path):
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            v = r["schema_version"]
            if v == "v1":
                d = r["data"]
                di = d["device_info"]
                names = di.get("compute_devices", [])
                for s in d["scenes"]:
                    st = s["stats"]
                    if st.get("result", "OK") != "OK":
                        continue
                    yield dict(sub=r["id"], schema=v, dtype=di["device_type"],
                               ndev=len(names), dev=str(names[0]) if names else "",
                               version=d["blender_version"]["version"],
                               scene=s["name"], t=st["total_render_time"],
                               mem=st.get("device_peak_memory"))
            elif v == "v3":
                for d in r["data"]:
                    di = d["device_info"]
                    names = di.get("compute_devices", [])
                    st = d["stats"]
                    if "total_render_time" not in st:
                        continue
                    yield dict(sub=r["id"], schema=v, dtype=di["device_type"],
                               ndev=len(names),
                               dev=names[0]["name"] if names else "",
                               version=d["blender_version"]["version"],
                               scene=d["scene"]["label"], t=st["total_render_time"],
                               mem=st.get("device_peak_memory"))


def iter_v4_spm(path):
    with open(path) as f:
        for line in f:
            r = json.loads(line)
            if r["schema_version"] != "v4":
                continue
            for d in r["data"]:
                st = d["stats"]
                if "samples_per_minute" not in st:
                    continue
                di = d["device_info"]
                yield dict(dtype=di["device_type"], ndev=len(di.get("compute_devices", [])),
                           scene=d["scene"]["label"], spm=st["samples_per_minute"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jsonl")
    ap.add_argument("--out", default="data/derived")
    ap.add_argument("--min-scenes", type=int, default=4)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    rows = [r for r in iter_full(a.jsonl) if r["t"] and r["t"] > 0]
    # one device per submission for GPUs so a time is attributable to one device
    rows = [r for r in rows if r["dtype"] == "CPU" or r["ndev"] == 1]
    # drop scenes seen rarely
    cnt = defaultdict(int)
    for r in rows:
        cnt[r["scene"]] += 1
    scenes = sorted(s for s, c in cnt.items() if c >= 500)
    rows = [r for r in rows if r["scene"] in scenes]

    per_sub = defaultdict(dict)
    meta = {}
    for r in rows:
        key = r["sub"]
        per_sub[key].setdefault(r["scene"], r["t"])
        meta[key] = (r["dtype"], r["dev"], r["version"], r["schema"])

    ref = {}
    for s in scenes:
        ts = [per_sub[k][s] for k in per_sub if s in per_sub[k]]
        ref[s] = statistics.median(ts)

    hosts = []
    for k, sc in per_sub.items():
        if len(sc) < a.min_scenes:
            continue
        ratios = [sc[s] / ref[s] for s in sc]
        rel = statistics.median(ratios)
        resid = [math.log(sc[s] / ref[s] / rel) for s in sc]
        hosts.append(dict(host=k[:8], dtype=meta[k][0], dev=meta[k][1], version=meta[k][2],
                          schema=meta[k][3], nscenes=len(sc), rel_time=rel,
                          resid_sd=statistics.pstdev(resid)))
    hosts.sort(key=lambda h: h["host"])
    with open(out / "host_profiles.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(hosts[0].keys()))
        w.writeheader()
        for h in hosts:
            w.writerow({k: (round(v, 6) if isinstance(v, float) else v) for k, v in h.items()})
    with open(out / "scene_reference.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scene", "n_records", "median_s", "p10_s", "p90_s"])
        for s in scenes:
            ts = sorted(per_sub[k][s] for k in per_sub if s in per_sub[k])
            q = lambda p: ts[int(p * (len(ts) - 1))]
            w.writerow([s, len(ts), round(ref[s], 3), round(q(.1), 3), round(q(.9), 3)])

    # v4 cross-check: median samples/min per (scene, class), single-device only
    agg = defaultdict(list)
    for r in iter_v4_spm(a.jsonl):
        if r["dtype"] != "CPU" and r["ndev"] != 1:
            continue
        agg[(r["scene"], "GPU" if r["dtype"] in GPU_TYPES else r["dtype"])].append(r["spm"])
    with open(out / "v4_spm_by_class.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["scene", "class", "n", "median_spm"])
        for (s, c), v in sorted(agg.items()):
            w.writerow([s, c, len(v), round(statistics.median(v), 3)])
    print(f"hosts={len(hosts)} scenes={scenes}", file=sys.stderr)


if __name__ == "__main__":
    main()
