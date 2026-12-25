"""Assemble submission/ from the built paper: manuscript PDF, LaTeX source bundle, abstract text and a checksum manifest."""
import hashlib
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUB = ROOT / "submission"
PAPER = ROOT / "paper"


def macros():
    m = {}
    for line in (PAPER / "generated" / "macros.tex").read_text().splitlines():
        r = re.match(r"\\newcommand\{\\([A-Za-z]+)\}\{(.*)\}$", line)
        if r:
            m[r.group(1)] = r.group(2)
    return m


def abstract_text(tex, m):
    a = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", tex, re.S).group(1)
    a = re.sub(r"\\([A-Za-z]+)\{\}", lambda r: m.get(r.group(1), r.group(0)), a)
    a = a.replace("\\%", "%").replace("~", " ")
    a = re.sub(r"\s+", " ", a).strip()
    assert "\\" not in a, a
    return a


def used_figures(tex):
    return sorted(set(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", tex)))


def used_tables(tex):
    return sorted(set(re.findall(r"\\input\{(generated/[^}]+)\}", tex)))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    tex = (PAPER / "paper.tex").read_text()
    m = macros()
    SUB.mkdir(exist_ok=True)
    (SUB / "manuscript").mkdir(exist_ok=True)
    shutil.copy(PAPER / "paper.pdf", SUB / "manuscript" / "manuscript.pdf")
    ab = abstract_text(tex, m)
    kw = re.search(r"\\begin\{IEEEkeywords\}(.*?)\\end\{IEEEkeywords\}", tex, re.S).group(1).strip()
    title = re.search(r"\\title\{(.*?)\}\n", tex, re.S).group(1)
    n = len(ab.split())
    (SUB / "abstract.txt").write_text(f"{ab}\n")
    (SUB / "keywords.txt").write_text(kw + "\n")
    (SUB / "title.txt").write_text(title + "\n")
    (SUB / "metadata.txt").write_text(f"abstract_words: {n}\nkeywords: {kw}\ntitle: {title}\n")
    files = ["paper.tex", "references.bib"] + [f"{t}" for t in used_tables(tex)] + ["generated/macros.tex"]
    figs = used_figures(tex)
    zp = SUB / "manuscript" / "source.zip"
    fixed = (2026, 12, 24, 0, 0, 0)
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(set(files)):
            zi = zipfile.ZipInfo(f"source/paper/{f}", fixed)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, (PAPER / f).read_bytes())
        for f in figs:
            zi = zipfile.ZipInfo(f"source/results/figures/{f}", fixed)
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, (ROOT / "results" / "figures" / f).read_bytes())
        zi = zipfile.ZipInfo("source/README.txt", fixed)
        zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, "Build: cd source/paper && tectonic paper.tex (or pdflatex/bibtex). "
                       "Figures are read from ../results/figures. Figures PDF only; PNG copies are in the artifact repository.\n")
    man = []
    for p in sorted(SUB.rglob("*")):
        if p.is_file() and p.name != "manifest.sha256":
            man.append(f"{sha(p)}  {p.relative_to(SUB)}")
    (SUB / "manifest.sha256").write_text("\n".join(man) + "\n")
    print(f"abstract words: {n}; figures: {len(figs)}; tables: {len(used_tables(tex))}")
    if n > 250:
        print("WARNING: abstract over 250 words", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
