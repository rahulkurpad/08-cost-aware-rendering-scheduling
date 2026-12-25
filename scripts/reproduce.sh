#!/usr/bin/env bash
# Reproduce tests, results, figures and the PDF.
#   scripts/reproduce.sh            full run: 100 seeds, all sweeps, PDF
#   scripts/reproduce.sh --quick    smoke run: 8 seeds, all sweeps except the COST parameter ablation, scratch output
#   scripts/reproduce.sh --refresh-data   also rebuild data/derived from a fresh download (results will differ)
#   scripts/reproduce.sh --renders        also re-run the measured Blender renders (needs BLENDER, SCENES, DOWNLOADS; about 35 min)
# The full run first tunes RDB on seeds 5000-5039 (results/tuning/frozen.json), then evaluates on seeds 0-99 and 10000-10099.
# The full run also checks the simulator against queueing formulas (results/raw/sanity*.csv).
# Environment: TECTONIC=/path/to/tectonic (0.17.x) for the PDF; PYTHON=python3.13.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="${PYTHON:-python3}"
QUICK=0
RENDERS=0
REFRESH=0
for a in "$@"; do
  case "$a" in
    --quick) QUICK=1 ;;
    --refresh-data) REFRESH=1 ;;
    --renders) RENDERS=1 ;;
    *) echo "unknown option $a" >&2; exit 2 ;;
  esac
done

if [ ! -d .venv ]; then
  "$PY" -m venv .venv
  .venv/bin/pip install -q -r requirements.lock
fi
VPY=.venv/bin/python

if [ "$REFRESH" = 1 ]; then
  mkdir -p data/download
  curl -fsS -o data/download/opendata.zip https://opendata.blender.org/snapshots/opendata-latest.zip
  shasum -a 256 data/download/opendata.zip
  echo "The snapshot changes daily. The recorded hash is 464d5dfd...fb76; a different hash means different derived tables."
  (cd data/download && unzip -o -q opendata.zip)
  "$VPY" scripts/extract_opendata.py data/download/opendata-*.jsonl --out data/derived
fi

for f in host_profiles.csv scene_reference.csv v4_spm_by_class.csv; do
  shasum -a 256 "data/derived/$f"
done

"$VPY" -m pytest -q -p no:cacheprovider

SAN_SEEDS=40
SAN_N=20000

if [ "$QUICK" = 1 ]; then
  OUT="$(mktemp -d)"
  "$VPY" scripts/run_experiments.py --seeds 8 --quick --out "$OUT/raw"
  "$VPY" scripts/sanity_check.py --seeds 4 --n 4000 --out "$OUT/raw"
  "$VPY" scripts/analyze.py --raw "$OUT/raw" --figdir "$OUT/figures" --gen "$OUT/generated"
  echo "quick output in $OUT (tracked files untouched)"
  exit 0
fi

"$VPY" scripts/tune_rdb.py
"$VPY" scripts/run_experiments.py --seeds 100
if [ "$RENDERS" = 1 ]; then
  "$VPY" scripts/real_renders.py
fi
"$VPY" scripts/sanity_check.py --seeds "$SAN_SEEDS" --n "$SAN_N" > /dev/null
"$VPY" scripts/analyze.py
rm -f results/pilot/pilot_log.txt
"$VPY" scripts/pilot.py > /dev/null

TECT="${TECTONIC:-tectonic}"
if command -v "$TECT" >/dev/null 2>&1; then
  TECT_PATH="$(command -v "$TECT")"
  export SOURCE_DATE_EPOCH=1798000000
  (cd paper && "$TECT_PATH" paper.tex)
  TECT_PATH="$TECT_PATH" "$VPY" - <<'PYEOF'
import hashlib, json, os, re, subprocess
p = "paper/paper.pdf"
data = open(p, "rb").read()
tp = os.environ["TECT_PATH"]
v = subprocess.run([tp, "--version"], capture_output=True, text=True).stdout.strip()
try:
    import pymupdf
    pages = len(pymupdf.open(p))
except ImportError:
    pages = None
info = {"pdf_sha256": hashlib.sha256(data).hexdigest(), "pages": pages, "engine": v,
        "tectonic_path": os.path.basename(tp), "source_date_epoch": int(os.environ["SOURCE_DATE_EPOCH"])}
json.dump(info, open("results/raw/pdf_build.json", "w"), indent=1)
print("pdf sha256", info["pdf_sha256"], "pages", pages)
PYEOF
else
  echo "tectonic not found; set TECTONIC to build the PDF" >&2
fi
