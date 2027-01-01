"""Tables, macros and figures for this revision from results/v3/runs.csv, results/v3/frozen_v3.json
and results/calibration/{calibration,validation}.json. Writes paper/generated/v3_*.tex,
paper/generated/macros_v3.tex and results/figures/fig_v3_*.{pdf,png}, and the preregistered
hypothesis outcomes to results/v3/hypotheses.json.

  python scripts/analyze_v3.py [--runs results/v3/runs.csv] [--gen paper/generated] [--figdir results/figures]
"""
import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from analyze import macro_name, savefig  # noqa: E402
from rendersched.stats import boot_ci, paired_diff_ci  # noqa: E402

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MIN = 1 / 60
LABEL = {"FIFO": "FIFO / fastest", "SJF": "SJF / fastest", "DEADLINE": "EDF / fastest", "FAIR": "FAIR / fastest",
         "COST": "FIFO / cost-aware", "COST-T": "FIFO / cost-aware, tuned", "EDF-COST": "EDF / cost-aware",
         "EDF-COST-T": "EDF / cost-aware, tuned", "MATCH-T": "MATCH, tuned", "RDB": "RDB (frozen)",
         "RDB-SG-T": "RDB-SG, tuned", "RDB-SG-Cal-T": "RDB-SG-Cal"}
MAIN = ["FIFO", "SJF", "DEADLINE", "FAIR", "COST", "COST-T", "EDF-COST", "EDF-COST-T", "MATCH-T", "RDB", "RDB-SG-T"]
TRUTHS = [("plain", "uncalibrated"), ("overhead", "overhead only"), ("interference", "interference only"),
          ("full", "overhead + interference"), ("stress", "10$\\times$ overhead + interference")]
CAL_POL = ["FIFO", "DEADLINE", "EDF-COST-T", "MATCH-T", "RDB", "RDB-SG-T", "RDB-SG-Cal-T"]
BPOL = ["RDB-SG-T", "DEADLINE", "EDF-COST-T"]


def load(path):
    g = defaultdict(lambda: defaultdict(dict))
    g["_n"] = 0
    with open(path) as f:
        for r in csv.DictReader(f):
            g["_n"] += 1
            row = {}
            for k, v in r.items():
                if k in ("block", "value", "sched"):
                    continue
                try:
                    row[k] = float(v)
                except ValueError:
                    pass
            g[(r["block"], r["value"])][r["sched"]][int(r["seed"])] = row
    if ("main", "busy") in g:
        g[("calibration", "plain")].update({s: g[("main", "busy")][s] for s in CAL_POL if s in g[("main", "busy")]})
    return g


def col(g, key, s, m):
    d = g[key][s]
    return np.array([d[k][m] for k in sorted(d)])


def pdiff(g, ka, a, kb, b, m, k=1.0, rel=False):
    x, y = col(g, ka, a, m), col(g, kb, b, m)
    if rel:
        return boot_ci(100 * (x - y) / y, seed=5)
    return tuple(v * k for v in paired_diff_ci(x, y, seed=5))


def f(ci, fm="+.1f"):
    return f"{ci[0]:{fm}} [{ci[1]:{fm}}, {ci[2]:{fm}}]"


def key(s):
    return s.replace("-", "")


def put(mac, name, ci, fm="+.1f"):
    for tag, v in zip(("", "lo", "hi"), ci):
        mac[name + tag] = f"{v:{fm}}"


def write(gen, name, lines):
    (gen / name).write_text("\n".join(lines) + "\n")


M = ("main", "busy")
ABS = [("cost_per_job", "Cost/job", ".3f", 1), ("deadline_ok", "Dl.", ".3f", 1), ("mean_wait", "Wait", ".0f", MIN),
       ("p99_wait", "P99", ".0f", MIN), ("max_wait", "Max", ".0f", MIN), ("starved", "$>$2\\,h", ".3f", 1),
       ("starved_4h", "$>$4\\,h", ".3f", 1), ("under_wait", "Under", ".0f", MIN), ("over_wait", "Over", ".0f", MIN),
       ("jain_bsd", "Jain", ".2f", 1), ("throughput_jph", "Jobs/h", ".1f", 1), ("util_up_arr", "Util.", ".2f", 1)]


def main_tables(g, gen, mac):
    lines = ["\\begin{tabular}{l" + "r" * len(ABS) + "}", "\\toprule",
             "Policy & " + " & ".join(c[1] for c in ABS) + " \\\\", "\\midrule"]
    for s in MAIN:
        lines.append(LABEL[s] + " & " + " & ".join(f"{col(g, M, s, m).mean() * k:{fm}}" for m, _, fm, k in ABS) + " \\\\")
        for m, _, fm, k in ABS:
            mac[f"VA{key(s)}{m.replace('_', '')}"] = f"{col(g, M, s, m).mean() * k:{fm}}"
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "v3_main.tex", lines)
    cmp = [("cost_per_job", "cost (\\%)", 1, True), ("deadline_ok", "dl.\\ (pp)", 100, False),
           ("p99_wait", "P99 (min)", MIN, False), ("max_wait", "max (min)", MIN, False),
           ("starved", "$>$2\\,h (pp)", 100, False), ("throughput_jph", "jobs/h", 1, False)]
    lines = ["\\begin{tabular}{l" + "r" * len(cmp) + "}", "\\toprule",
             "RDB-SG $-$ policy & " + " & ".join("$\\Delta$" + c[1] for c in cmp) + " \\\\", "\\midrule"]
    for b in ["RDB", "DEADLINE", "EDF-COST", "EDF-COST-T", "COST-T", "MATCH-T"]:
        cells = []
        for m, _, k, rel in cmp:
            ci = pdiff(g, M, "RDB-SG-T", M, b, m, k=k, rel=rel)
            cells.append(f(ci))
            put(mac, f"VS{key(b)}{m.replace('_', '')}", ci)
        lines.append(LABEL[b] + " & " + " & ".join(cells) + " \\\\")
    lines += ["\\midrule"]
    for b in ["EDF-COST", "COST"]:
        cells = []
        for m, _, k, rel in cmp:
            ci = pdiff(g, M, b + "-T", M, b, m, k=k, rel=rel)
            cells.append(f(ci))
            put(mac, f"VT{key(b)}{m.replace('_', '')}", ci)
        lines.append(f"{LABEL[b + '-T']} $-$ untuned & " + " & ".join(cells) + " \\\\")
    for b in ["DEADLINE", "EDF-COST-T"]:
        cells = []
        for m, _, k, rel in cmp:
            ci = pdiff(g, M, "MATCH-T", M, b, m, k=k, rel=rel)
            cells.append(f(ci))
            put(mac, f"VM{key(b)}{m.replace('_', '')}", ci)
        lines.append(f"MATCH, tuned $-$ {LABEL[b]} & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "v3_paired.tex", lines)


def billing(g, gen, mac):
    bills = [("cost_per_job", "Busy"), ("cost_job_lease900", "Lease 15\\,min"), ("cost_job_lease3600", "Lease 1\\,h"),
             ("cost_job_lease14400", "Lease 4\\,h"), ("cost_job_win100", "Always on")]
    lines = ["\\begin{tabular}{l" + "r" * len(bills) + "}", "\\toprule",
             "Change from FIFO (\\%) & " + " & ".join(b[1] for b in bills) + " \\\\", "\\midrule"]
    for s in ["DEADLINE", "EDF-COST-T", "COST-T", "MATCH-T", "RDB", "RDB-SG-T"]:
        cells = []
        for m, nm in bills:
            ci = pdiff(g, M, s, M, "FIFO", m, rel=True)
            cells.append(f"{ci[0]:+.1f}")
            mac[f"VB{key(s)}{m.replace('_', '')}"] = f"{ci[0]:+.1f}"
        lines.append(LABEL[s] + " & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "v3_billing.tex", lines)


def hypotheses(g, mac, frozen):
    out = {}
    p99 = pdiff(g, M, "RDB-SG-T", M, "RDB", "p99_wait", rel=True)
    mx = pdiff(g, M, "RDB-SG-T", M, "RDB", "max_wait", k=MIN)
    dl = pdiff(g, M, "RDB-SG-T", M, "RDB", "deadline_ok", k=100)
    out["H1"] = dict(p99_rel=p99, max_diff_min=mx, deadline_pp=dl,
                     p99_met=bool(p99[0] <= -20.0), max_met=bool(mx[0] < 0), deadline_met=bool(dl[0] >= -1.0))
    h2 = {}
    for b in ["EDF-COST-T", "MATCH-T"]:
        c = pdiff(g, M, "RDB-SG-T", M, b, "cost_per_job", rel=True)
        d = pdiff(g, M, "RDB-SG-T", M, b, "deadline_ok", k=100)
        h2[b] = dict(cost_rel=c, deadline_pp=d, cheaper=bool(c[2] < 0), deadline_not_lower=bool(d[1] >= 0 or d[0] >= 0),
                     met=bool(c[2] < 0 and d[1] > 0))
    out["H2"] = h2
    h3 = {}
    for s in BPOL:
        for b in (1.1, 1.25, 1.5, 2.0):
            for pol in ("reject", "delay", "degrade"):
                k = ("budget", f"{b}/{pol}")
                ddl = pdiff(g, k, s, M, s, "deadline_ok", k=100)
                rej = col(g, k, s, "reject_frac").mean()
                over = col(g, k, s, "cap_over_max").max()
                binding = bool(ddl[0] < -1.0 or rej > 0.01)
                h3[f"{s}/{b}/{pol}"] = dict(deadline_pp=ddl, reject=float(rej), cap_over_max=float(over),
                                            binding=binding, cap_held=bool(over <= 0.01))
    out["H3"] = h3
    nb = [v for v in h3.values() if v["binding"]]
    out["H3_summary"] = dict(binding_cells=len(nb), cells=len(h3),
                             cap_held_in_binding=sum(v["cap_held"] for v in nb))
    signs = {}
    for t, _ in TRUTHS:
        c = pdiff(g, ("calibration", t), "RDB-SG-T", ("calibration", t), "EDF-COST-T", "cost_per_job", rel=True)
        signs[t] = c
    gain = pdiff(g, ("calibration", "full"), "RDB-SG-Cal-T", ("calibration", "full"), "RDB-SG-T", "deadline_ok", k=100)
    out["H4"] = dict(cost_rel_by_truth=signs, sign_unchanged=bool(np.sign(signs["full"][0]) == np.sign(signs["plain"][0])),
                     cal_gain_pp=gain, cal_gain_met=bool(gain[0] >= 0.5))
    mac["VHonepnineninemet"] = "met" if out["H1"]["p99_met"] else "not met"
    mac["VHonemaxmet"] = "met" if out["H1"]["max_met"] else "not met"
    mac["VHonedlmet"] = "met" if out["H1"]["deadline_met"] else "not met"
    for b in ["EDF-COST-T", "MATCH-T"]:
        mac[f"VHtwo{key(b)}met"] = "met" if h2[b]["met"] else "not met"
    mac["VHthreebinding"] = str(out["H3_summary"]["binding_cells"])
    mac["VHthreecells"] = str(out["H3_summary"]["cells"])
    mac["VHthreeheld"] = str(out["H3_summary"]["cap_held_in_binding"])
    mac["VHfoursign"] = "met" if out["H4"]["sign_unchanged"] else "not met"
    mac["VHfourgain"] = "met" if out["H4"]["cal_gain_met"] else "not met"
    put(mac, "VHfourgainpp", gain, "+.2f")
    put(mac, "VHonepnineninerel", p99)
    put(mac, "VHonemaxmin", mx, "+.0f")
    put(mac, "VHonedlpp", dl)
    lines = ["\\begin{tabular}{p{0.52\\columnwidth}p{0.18\\columnwidth}l}", "\\toprule",
             "Preregistered test & Estimate & Outcome \\\\", "\\midrule",
             f"H1 RDB-SG P99 wait $\\le -20$\\% vs RDB & {p99[0]:+.1f}\\% & {mac['VHonepnineninemet']} \\\\",
             f"H1 RDB-SG max wait lower than RDB & {mx[0]:+.0f} min & {mac['VHonemaxmet']} \\\\",
             f"H1 RDB-SG deadline loss $\\le 1$ point & {dl[0]:+.1f} pp & {mac['VHonedlmet']} \\\\"]
    for b in ["EDF-COST-T", "MATCH-T"]:
        lines.append(f"H2 RDB-SG cheaper than {LABEL[b]} with higher deadline success & "
                     f"{h2[b]['cost_rel'][0]:+.1f}\\%, {h2[b]['deadline_pp'][0]:+.1f} pp & {mac['VHtwo' + key(b) + 'met']} \\\\")
    lines.append(f"H3 cap held (overrun $\\le 1$\\%) in binding cells & {out['H3_summary']['cap_held_in_binding']} of "
                 f"{out['H3_summary']['binding_cells']} & {'met' if out['H3_summary']['cap_held_in_binding'] == out['H3_summary']['binding_cells'] else 'not met'} \\\\")
    mac["VHthreemet"] = "met" if out["H3_summary"]["cap_held_in_binding"] == out["H3_summary"]["binding_cells"] else "not met"
    lines.append(f"H4a sign of RDB-SG $-$ EDF/cost-aware (tuned) cost unchanged by calibration & "
                 f"{signs['plain'][0]:+.1f}\\% $\\to$ {signs['full'][0]:+.1f}\\% & {mac['VHfoursign']} \\\\")
    lines.append(f"H4b calibration-aware planning $\\ge +0.5$ points & {gain[0]:+.2f} pp & {mac['VHfourgain']} \\\\")
    outcomes = [ln.rsplit("&", 1)[1].strip(" \\") for ln in lines[4:]]
    mac["VHtests"] = str(len(outcomes))
    mac["VHnotmet"] = str(sum(o == "not met" for o in outcomes))
    lines += ["\\bottomrule", "\\end{tabular}"]
    return out, lines


def budget(g, gen, mac, plt, figdir):
    cols = [("cost_per_job", "Cost/job", ".3f", 1), ("deadline_ok", "Dl.", ".3f", 1),
            ("reject_frac", "Rej.", ".3f", 1), ("p99_wait", "P99", ".0f", MIN), ("throughput_jph", "Jobs/h", ".1f", 1),
            ("cap_ratio", "Spend/cap", ".2f", 1), ("cap_over_max", "Overrun", ".3f", 1),
            ("bud_infeasible_frac", "Infeas.", ".3f", 1)]
    lines = ["\\begin{tabular}{llr" + "r" * len(cols) + "}", "\\toprule",
             "Policy & Rule & $\\beta$ & " + " & ".join(c[1] for c in cols) + " \\\\", "\\midrule"]
    for s in BPOL:
        lines.append(f"{LABEL[s]} & no cap & -- & " + " & ".join(
            (f"{col(g, M, s, m).mean() * k:{fm}}" if m in g[M][s][min(g[M][s])] and not math.isnan(col(g, M, s, m).mean()) else "--")
            for m, _, fm, k in cols) + " \\\\")
        for pol in ("reject", "delay", "degrade"):
            for b in (1.1, 1.25, 1.5, 2.0):
                kk = ("budget", f"{b}/{pol}")
                vals = []
                for m, _, fm, k in cols:
                    v = col(g, kk, s, m)
                    v = v.max() if m == "cap_over_max" else v.mean()
                    vals.append(f"{v * k:{fm}}")
                    mac[f"VBud{key(s)}{pol}{str(b).replace('.', 'p')}{m.replace('_', '')}"] = f"{v * k:{fm}}"
                lines.append(f" & {pol} & {b:g} & " + " & ".join(vals) + " \\\\")
        lines.append("\\midrule")
    lines[-1] = "\\bottomrule"
    lines.append("\\end{tabular}")
    write(gen, "v3_budget.tex", lines)
    pl = ["\\begin{tabular}{lr" + "rr" * 2 + "}", "\\toprule",
          " & & \\multicolumn{2}{c}{vs EDF / fastest} & \\multicolumn{2}{c}{vs EDF / cost-aware, tuned} \\\\",
          "Rule & $\\beta$ & $\\Delta$dl.\\ (pp) & $\\Delta$rej.\\ (pp) & $\\Delta$dl.\\ (pp) & $\\Delta$rej.\\ (pp) \\\\",
          "\\midrule"]
    for pol in ("reject", "delay", "degrade"):
        for b in (1.1, 1.25, 1.5, 2.0):
            kk = ("budget", f"{b}/{pol}")
            cells = []
            for o in ("DEADLINE", "EDF-COST-T"):
                for m in ("deadline_ok", "reject_frac"):
                    ci = pdiff(g, kk, "RDB-SG-T", kk, o, m, k=100)
                    cells.append(f(ci))
                    put(mac, f"VP{pol}{str(b).replace('.', 'p')}{key(o)}{m.replace('_', '')}", ci)
            pl.append(f"{pol} & {b:g} & " + " & ".join(cells) + " \\\\")
    pl += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "v3_budget_paired.tex", pl)
    for s in BPOL:
        for pol in ("reject", "delay", "degrade"):
            for b in (1.1, 1.25, 1.5, 2.0):
                v = col(g, ("budget", f"{b}/{pol}"), s, "rejected_end_frac").mean()
                mac[f"VBend{key(s)}{pol}{str(b).replace('.', 'p')}"] = f"{v:.3f}"
    fin, trans, n = [], [], 0
    by_pol = defaultdict(list)
    for s in BPOL:
        for pol in ("reject", "delay", "degrade"):
            for b in (1.1, 1.25, 1.5, 2.0):
                kk = ("budget", f"{b}/{pol}")
                cr, ov = col(g, kk, s, "cap_ratio"), col(g, kk, s, "cap_over_max")
                fin += list(cr)
                trans += list(ov)
                by_pol[pol] += list(cr)
                n += len(cr)
    fin, trans = np.array(fin), np.array(trans)
    mac["VBfinalmaxpct"] = f"{100 * (fin.max() - 1):.1f}"
    mac["VBfinalover"] = str(int((fin > 1 + 1e-9).sum()))
    mac["VBtransover"] = str(int((trans > 0.01).sum()))
    mac["VBtransmaxpct"] = f"{100 * trans.max():.0f}"
    mac["VBbudgetruns"] = f"{n:,}".replace(",", "{,}")
    for pol, v in by_pol.items():
        v = np.array(v)
        mac[f"VBfinalover{pol}"] = str(int((v > 1 + 1e-9).sum()))
        mac[f"VBfinalmax{pol}pct"] = f"{100 * (v.max() - 1):+.1f}"
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.1))
    betas = [1.1, 1.25, 1.5, 2.0]
    sty = {"reject": "-o", "delay": "--s", "degrade": ":^"}
    colr = {"RDB-SG-T": "#000000", "DEADLINE": "#D55E00", "EDF-COST-T": "#009E73"}
    for ax, (m, yl, k) in zip(axs, [("deadline_ok", "deadline success", 1), ("reject_frac", "share rejected", 1),
                                     ("p99_wait", "P99 wait (h)", 1 / 3600)]):
        for s in BPOL:
            for pol in ("reject", "delay", "degrade"):
                ys = [col(g, ("budget", f"{b}/{pol}"), s, m).mean() * k for b in betas]
                ax.plot(betas, ys, sty[pol], color=colr[s], ms=3, lw=1, label=f"{LABEL[s]}, {pol}")
            ax.axhline(col(g, M, s, m).mean() * k if m != "reject_frac" else 0, color=colr[s], lw=0.5, alpha=0.5)
        ax.set_xlabel("budget $\\beta$")
        ax.set_ylabel(yl)
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=3, fontsize=5.5)
    fig.tight_layout(rect=(0, 0, 1, 0.80))
    savefig(fig, figdir, "fig_v3_budget")


def calibration(g, gen, mac):
    cols = [("cost_per_job", "Cost/job", ".3f", 1), ("deadline_ok", "Dl.", ".3f", 1), ("p99_wait", "P99", ".0f", MIN),
            ("throughput_jph", "Jobs/h", ".1f", 1)]
    lines = ["\\begin{tabular}{l" + "rrrr" * 3 + "}", "\\toprule",
             " & \\multicolumn{4}{c}{Uncalibrated} & \\multicolumn{4}{c}{Overhead + interference} & "
             "\\multicolumn{4}{c}{Stress} \\\\",
             "Policy & " + " & ".join(c[1] for c in cols) * 1 + " & " + " & ".join(c[1] for c in cols) + " & "
             + " & ".join(c[1] for c in cols) + " \\\\", "\\midrule"]
    for s in CAL_POL:
        cells = []
        for t in ("plain", "full", "stress"):
            for m, _, fm, k in cols:
                v = col(g, ("calibration", t), s, m).mean() * k
                cells.append(f"{v:{fm}}")
                mac[f"VC{key(s)}{t}{m.replace('_', '')}"] = f"{v:{fm}}"
        lines.append(LABEL[s] + " & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "v3_calib.tex", lines)
    cmp = [("cost_per_job", "cost (\\%)", 1, True), ("deadline_ok", "dl.\\ (pp)", 100, False),
           ("p99_wait", "P99 (min)", MIN, False)]
    lines = ["\\begin{tabular}{ll" + "r" * len(cmp) + "}", "\\toprule",
             "Timing model & Comparison & " + " & ".join("$\\Delta$" + c[1] for c in cmp) + " \\\\", "\\midrule"]
    for t, tl in TRUTHS:
        for a, b, nm in [("RDB-SG-T", "EDF-COST-T", "RDB-SG $-$ EDF/cost-aware (tuned)"),
                         ("RDB-SG-T", "DEADLINE", "RDB-SG $-$ EDF/fastest"),
                         ("RDB-SG-Cal-T", "RDB-SG-T", "RDB-SG-Cal $-$ RDB-SG")]:
            cells = []
            for m, _, k, rel in cmp:
                ci = pdiff(g, ("calibration", t), a, ("calibration", t), b, m, k=k, rel=rel)
                cells.append(f(ci))
                put(mac, f"VD{t}{key(a)}{key(b)}{m.replace('_', '')}", ci)
            lines.append(f"{tl} & {nm} & " + " & ".join(cells) + " \\\\")
        lines.append("\\midrule")
    lines[-1] = "\\bottomrule"
    lines.append("\\end{tabular}")
    write(gen, "v3_calib_paired.tex", lines)
    for s in CAL_POL:
        ci = pdiff(g, ("calibration", "full"), s, ("calibration", "plain"), s, "deadline_ok", k=100)
        put(mac, f"VE{key(s)}dl", ci)
        ci = pdiff(g, ("calibration", "full"), s, ("calibration", "plain"), s, "cost_per_job", rel=True)
        put(mac, f"VE{key(s)}cost", ci)


def validation(gen, mac):
    v = json.load(open(ROOT / "results" / "calibration" / "validation.json"))
    c = json.load(open(ROOT / "results" / "calibration" / "calibration.json"))
    lines = ["\\begin{tabular}{llllrrr}", "\\toprule",
             "Test & Condition & Scene & Worker & Pred. & Meas. & Range \\\\", "\\midrule"]
    for r in v["rows"]:
        if r["kind"] == "mid-proportional":
            continue
        lines.append(f"{r['kind']} & {r['condition'].replace('+', '+').replace('x', '$\\times$')} & "
                     f"\\texttt{{{r['scene']}}} & {r['member']} & {r['predicted']:.2f} & {r['measured']:.2f} & "
                     f"{r['measured_min']:.2f}--{r['measured_max']:.2f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "v3_validation.tex", lines)
    for kind, s in v["summary"].items():
        k = kind.replace("-", "")
        mac[f"VV{k}med"] = f"{100 * (math.exp(s['median_abs_log_error']) - 1):.0f}"
        mac[f"VV{k}max"] = f"{100 * (math.exp(s['max_abs_log_error']) - 1):.0f}"
    mac["VVrenders"] = str(v["renders"])
    mac["VVminutes"] = f"{v['minutes']:.0f}"
    mac["VVloadmin"] = f"{v['load_min']:.0f}"
    mac["VVloadmax"] = f"{v['load_max']:.0f}"
    mac["VVloadmed"] = f"{v['load_median']:.0f}"
    rows = {(r["kind"], r["condition"], r["scene"], r["member"]): r for r in v["rows"]}
    for (kind, cond, sc, mem), r in rows.items():
        if kind in ("pair", "multi"):
            mac[f"VVm{cond.replace('+', 'p').replace('x', 'x')}{sc}{mem}"] = f"{r['measured']:.2f}"
    mac["VVsoloratiomax"] = f"{v['solo_ratio_max']:.1f}"
    mac["Califcpupct"] = f"{100 * (c['interf_cpu'] - 1):.0f}"
    mac["Califgpupct"] = f"{100 * (c['interf_gpu'] - 1):.0f}"
    sup = json.load(open(ROOT / "results" / "v3" / "superseded" / "frozen_v3_late-jobs-only.json"))
    mac["VZsuppnineninewait"] = f"{sup['info']['RDB-SG']['tuning_metrics']['p99_wait'] / 60:.0f}"
    mac["Calovcpu"] = f"{c['overhead_cpu_s']:.1f}"
    mac["Calovgpu"] = f"{c['overhead_gpu_s']:.1f}"
    mac["Califcpu"] = f"{c['interf_cpu']:.2f}"
    mac["Califgpu"] = f"{c['interf_gpu']:.2f}"


def tuning(gen, mac, frozen):
    lines = ["\\begin{tabular}{llrl}", "\\toprule", "Policy & Frozen parameters & Feasible & Tuning metrics \\\\",
             "\\midrule"]
    fmt = {"rdb_age_s": ("A", 1 / 3600, "h"), "rdb_guard_s": ("G", 1 / 3600, "h"), "rdb_lambda0": ("$\\lambda_0$", 1, ""),
           "rdb_kappa": ("$\\kappa$", 1, ""), "rdb_k_factor": ("$k$", 1, ""), "cost_tau": ("$\\tau$", 1, ""),
           "cost_theta": ("$\\theta$", 1, "")}
    for pol in ("RDB-SG", "EDF-COST", "COST", "MATCH"):
        p = frozen["params"][pol]
        info = frozen["info"][pol]
        ps = ", ".join(f"{fmt[k][0]}={'$\\infty$' if math.isinf(v) else f'{v * fmt[k][1]:g}'}{fmt[k][2]}" for k, v in p.items())
        tm = info["tuning_metrics"]
        lines.append(f"{pol} & {ps} & {info['feasible']}/{info['configs']} & dl.\\ {tm['deadline_ok']:.3f}, "
                     f"spend {tm['spend_ratio']:.3f}, P99 {tm['p99_wait'] / 60:.0f} min \\\\")
        for k, v in p.items():
            mac[f"VZ{key(pol)}{k.replace('rdb_', '').replace('_', '').replace('cost', '')}"] = \
                "\\ensuremath{\\infty}" if math.isinf(v) else f"{v * fmt[k][1]:g}"
        mac[f"VZ{key(pol)}feasible"] = str(info["feasible"])
        mac[f"VZ{key(pol)}dl"] = f"{tm['deadline_ok']:.3f}"
        mac[f"VZ{key(pol)}pnineninewait"] = f"{tm['p99_wait'] / 60:.0f}"
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "v3_tuning.tex", lines)
    mac["VZrdbdl"] = f"{frozen['rdb_tuning_deadline_ok']:.3f}"
    rdb = json.load(open(ROOT / "results" / "tuning" / "frozen.json"))["tuning_metrics"]
    mac["VZrdbpnineninewait"] = f"{rdb['p99_wait'] / 60:.0f}"
    rows = list(csv.DictReader(open(ROOT / "results" / "v3" / "tuning_RDB-SG.csv")))
    lines = ["\\begin{tabular}{rrrrrr}", "\\toprule", "$A$ (h) & $G$ (h) & Dl. & P99 & Max & Spend \\\\", "\\midrule",
             f"\\multicolumn{{2}}{{l}}{{RDB (frozen)}} & {rdb['deadline_ok']:.3f} & {rdb['p99_wait'] / 60:.0f} & "
             f"-- & {rdb['spend_ratio']:.3f} \\\\"]
    for r in rows:
        if float(r["rdb_lambda0"]) != 1.0 or r["rdb_guard_s"] not in ("inf", "43200.0"):
            continue
        g = "$\\infty$" if r["rdb_guard_s"] == "inf" else f"{float(r['rdb_guard_s']) / 3600:g}"
        lines.append(f"{float(r['rdb_age_s']) / 3600:g} & {g} & {float(r['deadline_ok']):.3f} & "
                     f"{float(r['p99_wait']) / 60:.0f} & {float(r['max_wait']) / 60:.0f} & {float(r['spend_ratio']):.3f} \\\\")
        if r["rdb_guard_s"] == "inf":
            a = f"{float(r['rdb_age_s']) / 3600:g}"
            mac[f"VF{a}dl"] = f"{float(r['deadline_ok']):.3f}"
            mac[f"VF{a}pnineninewait"] = f"{float(r['p99_wait']) / 60:.0f}"
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "v3_sgfrontier.tex", lines)


def tail_fig(g, plt, figdir):
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.3), sharey=True)
    order = MAIN
    for ax, (m, xl, k) in zip(axs, [("cost_per_job", "cost per job", 1), ("deadline_ok", "deadline success", 1),
                                     ("p99_wait", "P99 / max wait (h)", 1 / 3600)]):
        for i, s in enumerate(order):
            ci = boot_ci(col(g, M, s, m), n_boot=1000, seed=1)
            c = "#000000" if s.startswith("RDB") else "#777777"
            ax.errorbar(ci[0] * k, i, xerr=[[(ci[0] - ci[1]) * k], [(ci[2] - ci[0]) * k]], fmt="o", ms=3, color=c)
            if m == "p99_wait":
                ax.plot(col(g, M, s, "max_wait").mean() * k, i, "x", color=c, ms=4)
        ax.set_xlabel(xl)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels([LABEL[s] for s in order], fontsize=6)
    fig.tight_layout()
    savefig(fig, figdir, "fig_v3_main")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=str(ROOT / "results" / "v3" / "runs.csv"))
    ap.add_argument("--gen", default=str(ROOT / "paper" / "generated"))
    ap.add_argument("--figdir", default=str(ROOT / "results" / "figures"))
    ap.add_argument("--frozen", default=str(ROOT / "results" / "v3" / "frozen_v3.json"))
    ap.add_argument("--hyp", default=str(ROOT / "results" / "v3" / "hypotheses.json"))
    a = ap.parse_args()
    gen, figdir = Path(a.gen), Path(a.figdir)
    gen.mkdir(parents=True, exist_ok=True)
    figdir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 7, "svg.hashsalt": "p08"})
    g = load(a.runs)
    frozen = json.load(open(a.frozen))
    mac = {}
    main_tables(g, gen, mac)
    billing(g, gen, mac)
    budget(g, gen, mac, plt, figdir)
    calibration(g, gen, mac)
    validation(gen, mac)
    tuning(gen, mac, frozen)
    hyp, hl = hypotheses(g, mac, frozen)
    write(gen, "v3_hypotheses.tex", hl)
    tail_fig(g, plt, figdir)
    n = len(next(iter(g[M].values())))
    mac["VNseeds"] = str(n)
    mac["VNruns"] = f"{g['_n']:,}".replace(",", "{,}")
    out, seen = [], set()
    for k, v in mac.items():
        nm = macro_name(k)
        assert nm not in seen, nm
        seen.add(nm)
        out.append(f"\\newcommand{{\\{nm}}}{{{v}}}\n")
    (gen / "macros_v3.tex").write_text("".join(out))
    json.dump(hyp, open(a.hyp, "w"), indent=1, default=float)
    print(json.dumps({k: v for k, v in hyp.items() if k != "H3"}, indent=1, default=float))


if __name__ == "__main__":
    main()
