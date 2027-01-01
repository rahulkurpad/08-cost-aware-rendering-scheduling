#!/usr/bin/env bash
# Build the PDF twice with the pinned engine, record the build, assemble submission/ and run the readiness checker.
#   TECTONIC=/path/to/tectonic scripts/build_pdf.sh
set -euo pipefail
cd "$(dirname "$0")/.."
VPY=.venv/bin/python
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
import zlib
pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
    try:
        pages += len(re.findall(rb"/Type\s*/Page[^s]", zlib.decompress(m.group(1))))
    except zlib.error:
        pass
info = {"pdf_sha256": hashlib.sha256(data).hexdigest(), "pages": pages, "engine": v,
        "tectonic_path": os.path.basename(tp), "source_date_epoch": int(os.environ["SOURCE_DATE_EPOCH"])}
json.dump(info, open("results/raw/pdf_build.json", "w"), indent=1)
print("pdf sha256", info["pdf_sha256"], "pages", pages)
PYEOF
  FIRST="$(shasum -a 256 paper/paper.pdf | cut -d' ' -f1)"
  (cd paper && "$TECT_PATH" --keep-logs paper.tex > /dev/null 2>&1)
  cp paper/paper.log results/raw/tectonic.log
  SECOND="$(shasum -a 256 paper/paper.pdf | cut -d' ' -f1)"
  printf '{\n "first": "%s",\n "second": "%s"\n}\n' "$FIRST" "$SECOND" > results/raw/pdf_repeat.json
  [ "$FIRST" = "$SECOND" ] || { echo "PDF build is not deterministic" >&2; exit 1; }
  "$VPY" scripts/build_access.py   # IEEE Access PDF + source zip (container image research-texlive:2026)
  "$VPY" scripts/make_submission.py
  "$VPY" scripts/check_readiness.py || true
else
  echo "tectonic not found; set TECTONIC to build the PDF" >&2
fi
