import csv
from pathlib import Path

DERIVED = Path(__file__).resolve().parents[2] / "data" / "derived"


def load_hosts(path=None):
    path = Path(path) if path else DERIVED / "host_profiles.csv"
    out = []
    with open(path) as f:
        for r in csv.DictReader(f):
            out.append(dict(host=r["host"], dtype=r["dtype"], dev=r["dev"], version=r["version"],
                            rel=float(r["rel_time"]), sd=float(r["resid_sd"]), n=int(r["nscenes"])))
    return out


def load_scenes(path=None):
    path = Path(path) if path else DERIVED / "scene_reference.csv"
    with open(path) as f:
        return {r["scene"]: float(r["median_s"]) for r in csv.DictReader(f)}


def class_pools(hosts, lo=0.10, hi=0.90):
    """Per device class, hosts whose relative render time lies inside the [lo, hi] quantile band."""
    pools = {}
    for cls in sorted({h["dtype"] for h in hosts}):
        hs = sorted((h for h in hosts if h["dtype"] == cls), key=lambda h: (h["rel"], h["host"]))
        a, b = int(lo * (len(hs) - 1)), int(hi * (len(hs) - 1))
        pools[cls] = hs[a:b + 1]
    return pools
