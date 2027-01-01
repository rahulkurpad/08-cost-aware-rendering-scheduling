#!/usr/bin/env python3
"""Check submission/READINESS_CHECKLIST.md (the owner's 20-row list) and recompute its machine-checkable evidence.

usage: check_readiness.py [--offline] [--fast]

Exit 0 when the checklist is well formed and every PASS row's automated check holds; exit 1 otherwise. The verdict
line says whether the paper is submission-ready, which needs every row PASS or NOT-APPLICABLE. A not-ready verdict is
not an error: the checklist may record blockers, but not a PASS that this script cannot reproduce.

Rules:
- exactly the owner's 20 items, in order, each with an allowed status and non-empty evidence;
- every backticked repository path in a PASS row exists;
- rows that need a person or an external site (NEVER_PASS) are never PASS;
- each automated row is recomputed; a PASS row whose check fails is a problem;
- the GitHub rows are re-read from the GitHub API unless --offline;
- --fast skips the slow rows (full test suite and regeneration of tables into a temporary directory).
"""
import csv
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKLIST = ROOT / "submission" / "READINESS_CHECKLIST.md"
OWNER_LIST = Path.home() / "workspace" / "final-readiness-checklist.md"
STATUSES = {"PASS", "FAIL", "BLOCKED-HUMAN", "BLOCKED-EXTERNAL", "NOT-APPLICABLE"}
ITEMS = [
    "The research contribution is clearly differentiated from existing publications.",
    "All scientific claims are supported by experimental evidence.",
    "All automated tests pass, or deliberate exclusions are justified.",
    "Required full experiments have completed.",
    "Regenerated results have been compared against manuscript claims.",
    "Numerical discrepancies have been investigated and documented.",
    "Baseline comparisons are representative and fair.",
    "Statistical methods are appropriate.",
    "Limitations and unsuccessful outcomes are transparently reported.",
    "Datasets and external dependencies have verified provenance.",
    "The reproduction procedure works in the documented environment.",
    "External and hardware-dependent experiments are appropriately qualified.",
    "All citations are accurate and verified.",
    "AI-use disclosures are accurate and policy-compliant.",
    "The paper has no unsupported affiliations or endorsements.",
    "The repository is complete and references the correct manuscript.",
    "The final GitHub release is versioned and identifiable.",
    "The PDF is free from formatting and compilation problems.",
    "The target publication's submission requirements are satisfied.",
    "The human author has reviewed and approved all research claims and can defend the methodology.",
]
NEVER_PASS = {1, 7, 14, 16, 17, 19, 20}
API = "https://api.github.com/repos/rahulkurpad/research-artifacts"
TEX = ROOT / "paper" / "paper.tex"


def rows():
    out = []
    for line in CHECKLIST.read_text().splitlines():
        m = re.match(r"^\|\s*(\d+)\s*\|(.*?)\|\s*([A-Z-]+)\s*\|(.*)\|\s*$", line)
        if m:
            out.append(dict(n=int(m.group(1)), item=m.group(2).strip(), status=m.group(3), evidence=m.group(4).strip()))
    return out


def py(*a):
    return subprocess.run([sys.executable, *a], cwd=ROOT, capture_output=True, text=True)


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def macros():
    m = {}
    for f in ("macros.tex", "macros_v3.tex"):
        m.update(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}\{(.*)\}", (ROOT / "paper" / "generated" / f).read_text()))
    return m


def v3_section():
    t = TEX.read_text()
    return t[t.index("\\section{Starvation, Hard Budgets"):t.index("\\section{Limits of the Study}")]


# --- row checks -------------------------------------------------------------------------------

def c2_claims():
    t, m = TEX.read_text(), macros()
    used = set(re.findall(r"\\([A-Za-z]+)\{\}", t))
    known = {k for k in used if k in m}
    sec = re.sub(r"\\(?:ref|label|input|texttt|includegraphics|cite)\{[^}]*\}", "", v3_section())
    sec = re.sub(r"\\[A-Za-z]+\{\}", "", sec)
    allow = {"20000", "20099", "5000", "5007", "5039", "60", "40", "20", "0.10", "0.90", "12", "54", "1.1", "1.5",
             "2", "4", "16", "1", "5", "0", "3", "8", "95"}
    nums = [x for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?!\w)", sec) if x not in allow]
    h = json.loads((ROOT / "results" / "v3" / "hypotheses.json").read_text())
    probs = []
    if nums:
        probs.append(f"hand-typed numbers in the second-block section: {sorted(set(nums))}")
    if ("H4a is met" in t) != h["H4"]["sign_unchanged"]:
        probs.append("H4a wording disagrees with results/v3/hypotheses.json")
    if ("H4b is not met" in t) == h["H4"]["cal_gain_met"]:
        probs.append("H4b wording disagrees with results/v3/hypotheses.json")
    if h["H1"]["p99_met"] or "did not meet its main target" not in t:
        probs.append("H1 wording disagrees with results/v3/hypotheses.json")
    return "; ".join(probs) or None


def c3_tests(fast):
    if fast:
        return None
    r = py("-m", "pytest", "-q", "-p", "no:cacheprovider")
    tail = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-200:]
    return None if r.returncode == 0 and " passed" in tail and "failed" not in tail else tail


def _count(p):
    with open(p) as f:
        return sum(1 for _ in csv.DictReader(f))


def c4_experiments():
    want = {"results/v3/runs.csv": 7600, "results/raw/runs.csv": 37320, "results/interference/renders.csv": 108,
            "results/real_renders/renders.csv": 54}
    bad = [f"{k}: {_count(ROOT / k)} rows, want {v}" for k, v in want.items() if _count(ROOT / k) != v]
    fz = json.loads((ROOT / "results" / "v3" / "frozen_v3.json").read_text())
    if fz["runs"] != 9600 or any(i["configs"] != 60 for i in fz["info"].values()):
        bad.append("v3 tuning is not 4 x 60 configurations x 40 seeds")
    for f in ("tuning_RDB-SG.csv", "tuning_EDF-COST.csv", "tuning_COST.csv", "tuning_MATCH.csv"):
        rs = list(csv.DictReader(open(ROOT / "results" / "v3" / f)))
        if len(rs) != 60 or any(r["n_seeds"] != "40" for r in rs):
            bad.append(f"{f} incomplete")
    return "; ".join(bad) or None


def c5_regen(fast):
    if fast:
        return None
    bad = []
    with tempfile.TemporaryDirectory() as d:
        r = py("scripts/analyze_v3.py", "--gen", d, "--figdir", d, "--hyp", f"{d}/h.json")
        if r.returncode:
            return r.stderr[-300:]
        r = py("scripts/analyze.py", "--gen", d, "--figdir", d)
        if r.returncode:
            return r.stderr[-300:]
        for p in Path(d).glob("*.tex"):
            if p.read_bytes() != (ROOT / "paper" / "generated" / p.name).read_bytes():
                bad.append(p.name)
        if (Path(d) / "h.json").read_bytes() != (ROOT / "results" / "v3" / "hypotheses.json").read_bytes():
            bad.append("hypotheses.json")
    used = set(re.findall(r"\\([A-Za-z]+)\{\}", TEX.read_text()))
    m = macros()
    undefined = sorted(u for u in used if (u[:1].isupper() and u not in m and not u.startswith(("IEEE", "LaTeX"))))
    if undefined:
        bad.append(f"macros used but not generated: {undefined[:10]}")
    return f"regenerated outputs differ or are missing: {bad}" if bad else None


def c6_discrepancies():
    d = (ROOT / "docs" / "discrepancies.md").read_text()
    ri = json.loads((ROOT / "results" / "raw" / "run_info.json").read_text())
    pre = json.loads((ROOT / "results" / "v3" / "preregistration.json").read_text())
    probs = []
    if "note" not in ri or "cell by cell" not in ri["note"]:
        probs.append("run_info.json lacks the row-removal note")
    if "amendment_1" not in pre:
        probs.append("preregistration lacks the amendment record")
    if len(re.findall(r"^\d+\. \*\*", d, re.M)) < 5:
        probs.append("discrepancy log has fewer than five entries")
    for p in re.findall(r"`((?:results|scripts|docs)/[^`]+)`", d):
        if not (ROOT / p).exists():
            probs.append(f"discrepancy log cites missing {p}")
    return "; ".join(probs) or None


def c8_stats():
    s = (ROOT / "src" / "rendersched" / "stats.py").read_text()
    t = TEX.read_text()
    probs = []
    if "n_boot=5000" not in s or "percentile" not in s.lower():
        probs.append("stats.py is not the 5000-resample percentile bootstrap the paper describes")
    if "5{,}000 resamples" not in t or "paired" not in t:
        probs.append("paper does not state the bootstrap")
    if "did not correct for the number of metrics" not in t:
        probs.append("paper does not state the absence of a multiple-comparison correction")
    if "bootstrap" not in (ROOT / "tests" / "test_sim.py").read_text():
        probs.append("no bootstrap coverage test")
    return "; ".join(probs) or None


def c9_limits():
    t = TEX.read_text()
    h = (ROOT / "paper" / "generated" / "v3_hypotheses.tex").read_text()
    hyp = json.loads((ROOT / "results" / "v3" / "hypotheses.json").read_text())
    probs = []
    n_not = sum(not v for v in (hyp["H1"]["p99_met"], hyp["H4"]["cal_gain_met"]))
    if h.count("not met") < n_not:
        probs.append("an unmet hypothesis is missing from the table")
    for s in ("This revision's negative results", "\\input{generated/v3_hypotheses.tex}",
              "The validation renders do not support the calibration", "RDB-SG is not the best policy under a tight cap"):
        if s not in t:
            probs.append(f"missing: {s}")
    if not (ROOT / "results" / "v3" / "superseded" / "tuning_RDB-SG_late-jobs-only.csv").exists():
        probs.append("superseded tuning grid not kept")
    return "; ".join(probs) or None


def c10_provenance():
    card = (ROOT / "data" / "DATA_CARD.md").read_text()
    probs = []
    for f in ("host_profiles.csv", "scene_reference.csv", "v4_spm_by_class.csv"):
        if sha(ROOT / "data" / "derived" / f) not in card:
            probs.append(f"{f} hash not in DATA_CARD.md")
    src = (ROOT / "scripts" / "real_renders.py").read_text()
    pins = dict(re.findall(r'"([^"]+\.(?:dmg|zip))": "([0-9a-f]{64})"', src))
    for env in ("real_renders", "interference"):
        if json.loads((ROOT / "results" / env / "env.json").read_text())["pins"] != pins:
            probs.append(f"results/{env}/env.json pins differ")
    lock = (ROOT / "requirements.lock").read_text().split()
    if not all(re.match(r"^[A-Za-z0-9_.-]+==[0-9][^=]*$", x) for x in lock):
        probs.append("requirements.lock has an unpinned entry")
    cal = json.loads((ROOT / "results" / "calibration" / "calibration.json").read_text())
    if cal["source"] != "results/real_renders/renders.csv":
        probs.append("calibration source is not the calibration renders")
    if "interference" in (ROOT / "scripts" / "calibrate.py").read_text().split('"""', 2)[2]:
        probs.append("calibrate.py code reads the validation renders")
    if "a3f1cac7c5678f01661a92212f58480ae3b0634115d880dbc59e2953ded45667" not in (ROOT / "README.md").read_text():
        probs.append("README does not pin the Tectonic archive hash")
    return "; ".join(probs) or None


def c11_repro():
    log = (ROOT / "results" / "raw" / "reproduce_quick.log").read_text()
    lock = set((ROOT / "requirements.lock").read_text().split())
    frz = set((ROOT / "results" / "raw" / "reproduce_env.txt").read_text().split())
    probs = []
    if "quick output in" not in log or not re.search(r"\d+ passed", log) or "failed" in log:
        probs.append("results/raw/reproduce_quick.log does not show a passing quick run")
    if lock != frz:
        probs.append("environment of the recorded run differs from requirements.lock")
    info = json.loads((ROOT / "results" / "v3" / "run_info.json").read_text())
    if info["python"] != "3.13.13":
        probs.append("v3 runs not on the documented Python")
    return "; ".join(probs) or None


def c12_hardware():
    t = TEX.read_text()
    need = ["one host", "not a multi-machine measurement", "one laptop", "no real trace", "heavily loaded",
            "sensitivity analysis grounded in one machine"]
    miss = [s for s in need if s not in t]
    banned = [b for b in (r"multi-machine (?:experiment|measurement)s? (?:show|confirm)", r"real (?:render )?farm (?:shows|confirms)",
                          r"validated (?:interference|timing) model") if re.search(b, t, re.I)]
    return f"missing {miss}; overclaims {banned}" if miss or banned else None


def c13_bib():
    keys = re.findall(r"^@\w+\{([^,]+),", (ROOT / "paper" / "references.bib").read_text(), re.M)
    log = (ROOT / "docs" / "references_verification.md").read_text()
    miss = [k for k in keys if f"| {k} |" not in log]
    cited = {k.strip() for g in re.findall(r"\\cite\{([^}]+)\}", TEX.read_text()) for k in g.split(",")}
    unknown = sorted(cited - set(keys))
    unused = sorted(set(keys) - cited)
    probs = []
    if miss: probs.append(f"no verification record: {miss}")
    if unknown: probs.append(f"cited but not in bib: {unknown}")
    if unused: probs.append(f"in bib but never cited: {unused}")
    if "Re-check of subtitles" not in log:
        probs.append("subtitle re-check missing")
    return "; ".join(probs) or None


def c15_affiliation():
    t = TEX.read_text()
    head = t[t.index("\\author"):t.index("\\maketitle")]
    probs = []
    if "independent researcher" not in head:
        probs.append("author block does not state the independent affiliation")
    for b in (r"\bendorse", r"\bsponsor", r"in (?:partnership|collaboration) with", r"funded by", r"on behalf of",
              r"\bUniversity\b", r"\bInc\.", r"\bLtd\b"):
        if re.search(b, t, re.I):
            probs.append(f"paper contains '{b}'")
    if "no funding or competing interests" not in (ROOT / "submission" / "cover_letter.md").read_text():
        probs.append("cover letter lacks the funding statement")
    r = py("scripts/scan_repo.py")
    if r.returncode:
        probs.append(r.stdout.strip()[-200:])
    return "; ".join(probs) or None


def c18_pdf():
    b = json.loads((ROOT / "results" / "raw" / "pdf_build.json").read_text())
    probs = []
    if sha(ROOT / "paper" / "paper.pdf") != b["pdf_sha256"]:
        probs.append("paper/paper.pdf differs from results/raw/pdf_build.json")
    if b["engine"] != "Tectonic 0.17.0" or b["source_date_epoch"] != 1798000000 or not b["pages"]:
        probs.append("build record lacks engine, SOURCE_DATE_EPOCH or page count")
    rep = json.loads((ROOT / "results" / "raw" / "pdf_repeat.json").read_text())
    if not rep["first"] == rep["second"] == b["pdf_sha256"]:
        probs.append("two consecutive builds did not give the same PDF")
    log = ROOT / "results" / "raw" / "tectonic.log"
    lt = log.read_text() if log.exists() else ""
    if not lt:
        probs.append("results/raw/tectonic.log missing")
    if re.search(r"Overfull|undefined references|Citation .* undefined|Reference .* undefined|^error", lt, re.M):
        probs.append("TeX log has overfull boxes, undefined references or errors")
    return "; ".join(probs) or None


def c19_access():
    """Machine-checkable part of the venue row: the official-template build record and the files it describes."""
    a = json.loads((ROOT / "results" / "raw" / "access_build.json").read_text())
    sub = ROOT / "submission" / "manuscript"
    probs = []
    if a["template_zip_sha256"] != "60c7efc9db8ac9e8bdb31c550ad4e03cb6f258a878ececc0bc690b6203e45a67":
        probs.append("template hash is not the recorded official one")
    if sha(sub / "manuscript.pdf") != a["pdf_sha256"] or sha(sub / "source.zip") != a["source_zip_sha256"]:
        probs.append("submission files differ from results/raw/access_build.json")
    for k in ("builds_identical", "zip_rebuild_identical", "has_biography", "has_ai_disclosure", "under_40mb"):
        if not a[k]:
            probs.append(f"{k} is false")
    if a["fonts_not_embedded"] or a["overfull_over_1pt"] or not a["pages"]:
        probs.append("fonts not embedded, overfull boxes or no pages")
    log = (ROOT / "results" / "raw" / "access_pdflatex.log").read_text(errors="replace")
    if re.search(r"(Reference|Citation).*undefined|undefined references|^! ", log, re.M):
        probs.append("access_pdflatex.log has undefined references or errors")
    with zipfile.ZipFile(sub / "source.zip") as z:
        names = set(z.namelist())
    for need in ("ieeeaccess.cls", "paper_access.tex", "paper_access.bbl", "references.bib", "BUILD.txt"):
        if need not in names:
            probs.append(f"source.zip lacks {need}")
    if (ROOT / "paper" / "paper_access.tex").read_text() != (lambda m: m.build((ROOT / "paper" / "paper.tex").read_text()))(
            __import__("importlib").import_module("make_access_tex")):
        probs.append("paper_access.tex is not the current output of make_access_tex.py")
    return "; ".join(probs) or None


def c_package():
    sub = ROOT / "submission"
    need = ["manuscript/manuscript.pdf", "manuscript/source.zip", "abstract.txt", "title.txt", "keywords.txt",
            "metadata.txt", "cover_letter.md", "ai_disclosure.md", "venue_selection.md", "checklist.md"]
    probs = [f"missing {f}" for f in need if not (sub / f).exists()]
    listed = dict(ln.split("  ", 1)[::-1] for ln in (sub / "manifest.sha256").read_text().splitlines())
    for f, h in listed.items():
        if not (sub / f).exists() or sha(sub / f) != h:
            probs.append(f"manifest mismatch {f}")
    for p in sub.rglob("*"):
        rel = str(p.relative_to(sub))
        if p.is_file() and rel not in listed and rel not in ("manifest.sha256", "READINESS_CHECKLIST.md"):
            probs.append(f"not in manifest {rel}")
    with zipfile.ZipFile(sub / "manuscript" / "source.zip") as z:
        names = set(z.namelist())
    for g in re.findall(r"\\input\{(generated/[^}]+)\}", TEX.read_text()):
        if (g if g.endswith('.tex') else g + '.tex') not in names:
            probs.append(f"source.zip lacks {g}")
    if int(re.search(r"abstract_words: (\d+)", (sub / "metadata.txt").read_text()).group(1)) > 250:
        probs.append("abstract over 250 words")
    return "; ".join(probs) or None


def gh(path):
    req = urllib.request.Request(API + path, headers={"User-Agent": "p08-readiness"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def c16_public(offline):
    if offline:
        return "offline"
    try:
        gh("/contents/studies/08-cost-aware-rendering-scheduling")
    except Exception as e:
        return f"study not in the public repository: {e}"
    return c_package()


def c17_release(offline):
    if offline:
        return "offline"
    rel, tags = gh("/releases"), gh("/tags")
    return None if rel and tags else f"releases={len(rel)} tags={len(tags)}"


def main():
    offline, fast = "--offline" in sys.argv, "--fast" in sys.argv
    checks = {2: c2_claims, 3: lambda: c3_tests(fast), 4: c4_experiments, 5: lambda: c5_regen(fast),
              6: c6_discrepancies, 8: c8_stats, 9: c9_limits, 10: c10_provenance, 11: c11_repro, 12: c12_hardware,
              13: c13_bib, 15: c15_affiliation, 16: lambda: c16_public(offline), 17: lambda: c17_release(offline),
              18: lambda: c18_pdf() or c_package(), 19: c19_access}
    rs = rows()
    probs = []
    if OWNER_LIST.exists():
        owner = re.findall(r"^\d+\. (.+)$", OWNER_LIST.read_text(), re.M)
        if owner != ITEMS:
            probs.append("ITEMS differ from the owner's list")
    if [r["n"] for r in rs] != list(range(1, 21)):
        probs.append(f"rows are {[r['n'] for r in rs]}, want 1..20")
    for r in rs:
        if r["n"] <= 20 and r["item"] != ITEMS[r["n"] - 1]:
            probs.append(f"row {r['n']}: item text is not the owner's")
        if r["status"] not in STATUSES:
            probs.append(f"row {r['n']}: bad status {r['status']}")
        if not r["evidence"]:
            probs.append(f"row {r['n']}: no evidence")
        if r["status"] == "PASS" and r["n"] in NEVER_PASS:
            probs.append(f"row {r['n']}: may not be PASS without live human or external evidence")
        if r["status"] == "PASS":
            for p in re.findall(r"`([A-Za-z0-9_./-]+\.[a-z]{2,5})`", r["evidence"]):
                if "/" in p and not (ROOT / p).exists():
                    probs.append(f"row {r['n']}: cited path {p} does not exist")
        if r["n"] in checks:
            res = checks[r["n"]]()
            print(f"row {r['n']:2d} {r['status']:16s} check: {'ok' if res is None else res}")
            if r["status"] == "PASS" and res is not None:
                probs.append(f"row {r['n']}: PASS but check fails: {res}")
            if r["status"] != "PASS" and res is None and r["n"] not in NEVER_PASS:
                probs.append(f"row {r['n']}: check passes but row is {r['status']}")
    counts = {s: sum(r["status"] == s for r in rs) for s in sorted(STATUSES)}
    ready = not probs and all(r["status"] in ("PASS", "NOT-APPLICABLE") for r in rs)
    for p in probs:
        print("PROBLEM:", p)
    print("counts:", counts)
    print("verdict:", "SUBMISSION-READY" if ready else "NOT SUBMISSION-READY")
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
