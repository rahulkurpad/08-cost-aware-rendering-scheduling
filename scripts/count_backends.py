"""Count benchmark records by schema and device backend, and how many the host filters keep.

Reads the JSON-lines dump from stdin or a path. Writes data/derived/device_backend_counts.csv.
Usage: unzip -p data/download/opendata.zip 'opendata-*.jsonl' | python scripts/count_backends.py -
"""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def devices(r):
    v = r["schema_version"]
    data = r["data"]
    if v == "v1":
        yield data["device_info"]
    else:
        for d in data:
            yield d["device_info"]


def main():
    src = sys.stdin if sys.argv[1] == "-" else open(sys.argv[1])
    cnt = Counter()
    for line in src:
        r = json.loads(line)
        if r["schema_version"] not in ("v1", "v3", "v4"):
            continue
        for di in devices(r):
            n = len(di.get("compute_devices", []))
            cnt[(r["schema_version"], di["device_type"], "single" if n == 1 or di["device_type"] == "CPU" else "multi")] += 1
    out = ROOT / "data" / "derived" / "device_backend_counts.csv"
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["schema", "device_type", "devices", "device_entries"])
        for (s, t, m), c in sorted(cnt.items()):
            w.writerow([s, t, m, c])
    print(f"wrote {out}", file=sys.stderr)


if __name__ == "__main__":
    main()
