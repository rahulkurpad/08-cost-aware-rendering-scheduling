#!/usr/bin/env python3
"""Build the IEEE Access submission PDF and matching source zip from the official template.

usage: build_access.py

Steps: fetch or reuse the pinned official template (SHA-256 checked), regenerate paper/paper_access.tex, stage a flat
source directory, run pdflatex, bibtex, pdflatex, pdflatex (plus one more pass if cross-references moved), fail on any
LaTeX error, undefined citation or reference, BibTeX warning, or overfull box over 1 pt, build twice and require the same
PDF, zip the source, rebuild from the zip alone and require the same PDF, and write submission/manuscript/manuscript.pdf,
submission/manuscript/source.zip, results/raw/access_build.json and the checksums.

Engines: set PDFLATEX/BIBTEX to host binaries, otherwise the build runs in the container image TEX_IMAGE
(default research-texlive:2026) with CONTAINER_CLI (default finch), the study mounted at /work.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
SUB = ROOT / "submission" / "manuscript"
CACHE = PAPER / ".ieeeaccess"
MAIN = "paper_access"
TEMPLATE_NAME = "ACCESS_latex_template_20260513"
TEMPLATE_URL = "https://ieeeaccess.ieee.org/wp-content/uploads/2026/05/ACCESS_latex_template_20260513-1-1.zip"
TEMPLATE_SHA256 = "60c7efc9db8ac9e8bdb31c550ad4e03cb6f258a878ececc0bc690b6203e45a67"
SKIP = {"access.tex", "access.pdf", "access.log", "access.aux", "fig1.png", "equation3.png",
        "author1.png", "author2.png", "author3.png"}
EPOCH = "1798000000"
ZIP_DATE = (2026, 12, 31, 0, 0, 0)
IMAGE = os.environ.get("TEX_IMAGE", "research-texlive:2026")
CLI = os.environ.get("CONTAINER_CLI", "finch")


def sha(p) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def template_zip() -> Path:
    z = CACHE / f"{TEMPLATE_NAME}.zip"
    if z.exists() and sha(z) == TEMPLATE_SHA256:
        return z
    CACHE.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(TEMPLATE_URL, headers={"User-Agent": "curl/8"}), timeout=60) as r:
        data = r.read()
    if hashlib.sha256(data).hexdigest() != TEMPLATE_SHA256:
        sys.exit(f"official template at {TEMPLATE_URL} no longer matches SHA-256 {TEMPLATE_SHA256}; "
                 "record the new version and hash before building")
    z.write_bytes(data)
    return z


def tex_run(workdir: Path, cmd: str) -> subprocess.CompletedProcess:
    env_cmd = f"SOURCE_DATE_EPOCH={EPOCH} FORCE_SOURCE_DATE=1 {cmd}"
    if os.environ.get("PDFLATEX") or shutil.which("pdflatex"):
        return subprocess.run(["sh", "-c", env_cmd], cwd=workdir, capture_output=True, text=True)
    return subprocess.run([CLI, "run", "--rm", "-v", f"{workdir}:/work", "-w", "/work", IMAGE, "sh", "-c", env_cmd],
                          capture_output=True, text=True)


def stage_source(dest: Path) -> list:
    """Flat source tree: template files, main file, bib, generated inputs and the figures the paper uses."""
    tex = (PAPER / f"{MAIN}.tex").read_text()
    with zipfile.ZipFile(template_zip()) as z:
        for info in z.infolist():
            name = Path(info.filename).name
            if info.is_dir() or not name or name in SKIP:
                continue
            (dest / name).write_bytes(z.read(info))
    shutil.copy(PAPER / f"{MAIN}.tex", dest / f"{MAIN}.tex")
    shutil.copy(PAPER / "references.bib", dest / "references.bib")
    (dest / "generated").mkdir()
    inputs = sorted(set(re.findall(r"\\input\{(generated/[^}]+)\}", tex)))
    for g in inputs:
        shutil.copy(PAPER / g, dest / g)
    (dest / "figures").mkdir()
    figs = sorted(set(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex)))
    for f in figs:
        shutil.copy(ROOT / "results" / "figures" / f, dest / "figures" / f)
    return inputs + [f"figures/{f}" for f in figs]


def check_log(wd: Path) -> dict:
    log = (wd / f"{MAIN}.log").read_text(errors="replace")
    blg = (wd / f"{MAIN}.blg").read_text(errors="replace")
    bad = re.findall(r"(?m)^(?:! .*|LaTeX Warning: (?:Reference|Citation) .* undefined.*|LaTeX Warning: There were undefined.*"
                     r"|LaTeX Warning: Label .* multiply defined.*|LaTeX Warning: Label\(s\) may have changed.*)$", log)
    if bad or re.search(r"(?m)^(?:Warning--|I couldn't|Repeated entry|.*error message)", blg):
        sys.exit("LaTeX/BibTeX problems:\n" + "\n".join(bad) + "\n" + blg[-1200:])
    over, empty = [], 0
    for m in re.finditer(r"Overfull \\hbox \((\d+\.\d+)pt too wide\) (in paragraph at lines|in alignment at lines|detected at line|has occurred while \\output is active)[^\n]*\n([^\n]*)", log):
        if float(m.group(1)) <= 1.0:
            continue
        if m.group(3).strip() in ("[]", ""):
            empty += 1
        else:
            over.append(f"{float(m.group(1)):.1f}pt {m.group(0)[:100]!r}")
    if over:
        sys.exit("material overfull boxes (> 1 pt):\n" + "\n".join(over))
    return {"overfull_over_1pt": len(over), "empty_class_boxes_over_1pt": empty}


def build_in(wd: Path) -> dict:
    for step in (f"pdflatex -interaction=nonstopmode -halt-on-error {MAIN}", f"bibtex {MAIN}"):
        r = tex_run(wd, step)
        if r.returncode:
            sys.exit(f"{step} failed:\n{r.stdout[-1500:]}\n{r.stderr[-500:]}")
    for _ in range(3):
        r = tex_run(wd, f"pdflatex -interaction=nonstopmode -halt-on-error {MAIN}")
        if r.returncode:
            sys.exit(f"pdflatex failed:\n{r.stdout[-1500:]}")
        if "Rerun to get cross-references right" not in (wd / f"{MAIN}.log").read_text(errors="replace"):
            break
    return check_log(wd)


def pdf_facts(wd: Path) -> dict:
    info = tex_run(wd, f"pdfinfo {MAIN}.pdf").stdout
    fonts = tex_run(wd, f"pdffonts {MAIN}.pdf").stdout.splitlines()[2:]
    rows = [ln for ln in fonts if ln.strip()]
    not_emb = [ln.split()[0] for ln in rows if len(ln.split()) >= 5 and ln.split()[-5] != "yes"]
    pages = int(re.search(r"Pages:\s+(\d+)", info).group(1))
    return {"pages": pages, "fonts": len(rows), "fonts_not_embedded": not_emb,
            "page_size": re.search(r"Page size:\s+(.*)", info).group(1).strip()}


def main() -> int:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_access_tex.py")], check=True)
    template_zip()
    TMP = CACHE / "tmp"
    TMP.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="access-a-", dir=TMP) as ta, tempfile.TemporaryDirectory(prefix="access-b-", dir=TMP) as tb, \
            tempfile.TemporaryDirectory(prefix="access-z-", dir=TMP) as tz:
        a, b, z = Path(ta), Path(tb), Path(tz)
        files = stage_source(a)
        stage_source(b)
        over = build_in(a)
        build_in(b)
        pdf_a, pdf_b = sha(a / f"{MAIN}.pdf"), sha(b / f"{MAIN}.pdf")
        if pdf_a != pdf_b:
            sys.exit("two clean builds gave different PDFs")
        facts = pdf_facts(a)
        shutil.copy(a / f"{MAIN}.log", ROOT / "results" / "raw" / "access_pdflatex.log")
        log_path = ROOT / "results" / "raw" / "access_pdflatex.log"
        log_path.write_text("\n".join(line.rstrip() for line in log_path.read_text(errors="replace").splitlines()).rstrip() + "\n")
        SUB.mkdir(parents=True, exist_ok=True)
        zpath = SUB / "source.zip"
        keep = [p for p in sorted(a.rglob("*")) if p.is_file() and p.suffix not in (".aux", ".log", ".blg", ".out") and p != a / f"{MAIN}.pdf"
               ]
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in keep:
                zi = zipfile.ZipInfo(str(p.relative_to(a)), ZIP_DATE)
                zi.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(zi, p.read_bytes())
            zi = zipfile.ZipInfo("BUILD.txt", ZIP_DATE)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, f"Main file: {MAIN}.tex. Class: ieeeaccess.cls from the official IEEE Access LaTeX template "
                            f"{TEMPLATE_NAME} (zip SHA-256 {TEMPLATE_SHA256}), included unchanged.\n"
                            f"Build: pdflatex {MAIN}; bibtex {MAIN}; pdflatex {MAIN}; pdflatex {MAIN}.\n")
        with zipfile.ZipFile(zpath) as zf:
            zf.extractall(z)
        build_in(z)
        if sha(z / f"{MAIN}.pdf") != pdf_a:
            sys.exit("PDF rebuilt from source.zip differs from the submission PDF")
        shutil.copy(a / f"{MAIN}.pdf", SUB / "manuscript.pdf")
        text = tex_run(a, f"pdftotext {MAIN}.pdf -").stdout
    size = (SUB / "manuscript.pdf").stat().st_size, zpath.stat().st_size
    rec = {"template": TEMPLATE_NAME, "template_url": TEMPLATE_URL, "template_zip_sha256": TEMPLATE_SHA256,
           "image": IMAGE, "source_date_epoch": int(EPOCH), "pdf_sha256": pdf_a, "source_zip_sha256": sha(zpath),
           "pdf_bytes": size[0], "source_zip_bytes": size[1], **facts, **over,
           "builds_identical": True, "zip_rebuild_identical": True,
           "has_biography": "rahul kurpad is an independent researcher" in re.sub(r"\s+", " ", text).lower(),
           "has_ai_disclosure": "I used AI assistants" in re.sub(r"\s+", " ", text),
           "under_40mb": max(size) < 40_000_000, "source_files": len(keep) + 1}
    (ROOT / "results" / "raw" / "access_build.json").write_text(json.dumps(rec, indent=1) + "\n")
    print(json.dumps(rec, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
