"""Summaries, CIs, figures and LaTeX tables from results/raw/runs.csv."""
import argparse
import json
import csv
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import tables_extra
import render_analysis
import tables_rdb
from rendersched.config import Config
from rendersched.stats import boot_ci, paired_diff_ci

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MAIN = ["FIFO", "SJF", "DEADLINE", "COST", "FAIR"]
ALL = MAIN + ["COSTGREEDY"]
COL = {"FIFO": "#555555", "SJF": "#0072B2", "DEADLINE": "#D55E00", "COST": "#009E73",
       "FAIR": "#CC79A7", "COSTGREEDY": "#E69F00"}
METRICS = ["cost_per_job", "wasted_frac", "mean_wait", "p95_wait", "p99_wait", "max_wait", "mean_bsd",
           "deadline_ok", "starved", "starved_1h", "starved_4h", "large_wait", "large_starved",
           "light_wait", "heavy_wait", "jain_bsd", "util", "failures", "retries", "seat_util",
           "cost_job_idle50", "cost_job_idle100", "wasted_job", "busy_per_job", "price_per_busy_s",
           "costjob_CPU", "costjob_OPENCL", "costjob_CUDA", "costjob_OPTIX", "makespan", "horizon",
           "util_up_arr", "rho_svc", "util_up_all", "cost_job_win50", "cost_job_win100", "under_wait", "over_wait",
           "spend_ratio", "cost_job_lease", "lease_busy_frac", "mean_late", "p95_late", "dl_light", "dl_heavy", "dl_large"]
TIME_METRICS = ("under_wait", "over_wait", "mean_wait", "p95_wait", "p99_wait", "max_wait", "large_wait", "light_wait", "heavy_wait")
CLASSES = ("CPU", "OPENCL", "CUDA", "OPTIX")
FRAC_METRICS = ("deadline_ok", "starved", "starved_1h", "starved_4h", "large_starved", "wasted_frac",
                "util", "jain_bsd", "seat_util")


def load(path):
    rows = list(csv.DictReader(open(path)))
    for r in rows:
        r["seed"] = int(r["seed"])
        for k in r:
            if k not in ("sweep", "value", "sched", "seed"):
                r[k] = float(r[k])
    return rows


def group(rows):
    g = defaultdict(lambda: defaultdict(dict))
    for r in rows:
        g[(r["sweep"], r["value"])][r["sched"]][r["seed"]] = r
    return g


def col(g, key, sched, metric):
    d = g[key][sched]
    return np.array([d[s][metric] for s in sorted(d)])


def fnum(x, m):
    if m in TIME_METRICS:
        return f"{x / 60:.1f}"
    if m in FRAC_METRICS or m == "cost_per_job":
        return f"{x:.3f}"
    return f"{x:.2f}"


def is_baseline_dup(k):
    if k[0] in ("baseline", "cost_params", "fleet_scale") or k[0].startswith("heldout"):
        return False
    if k[0] == "skew":
        return k[1] == "base"
    try:
        return float(k[1]) == float(getattr(Config(), k[0]))
    except (ValueError, TypeError):
        return False


def tex_interval(mu, lo, hi, fmt):
    return f"{mu:{fmt}} [{lo:{fmt}}, {hi:{fmt}}]"


DIGITS = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def macro_name(k):
    """LaTeX command names are letters only; spell out digits (p99 -> pninenine)."""
    k = "".join(DIGITS[int(c)] if c.isdigit() else c for c in k)
    assert k.isalpha(), k
    return k


def write_macros(gen, mac):
    out, seen = [], set()
    for k, v in mac.items():
        n = macro_name(k)
        assert n not in seen, n
        seen.add(n)
        out.append(f"\\newcommand{{\\{n}}}{{{v}}}\n")
    (gen / "macros.tex").write_text("".join(out))


def savefig(fig, figdir, name):
    for ext in ("pdf", "png"):
        fig.savefig(figdir / f"{name}.{ext}", metadata={"CreationDate": None, "ModDate": None} if ext == "pdf" else None)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "results" / "raw"))
    ap.add_argument("--figdir", default=str(ROOT / "results" / "figures"))
    ap.add_argument("--gen", default=str(ROOT / "paper" / "generated"))
    a = ap.parse_args()
    raw, figdir, gen = Path(a.raw), Path(a.figdir), Path(a.gen)
    figdir.mkdir(parents=True, exist_ok=True)
    gen.mkdir(parents=True, exist_ok=True)
    rows = load(raw / "runs.csv")
    g = group(rows)
    nseeds = len(g[("baseline", "base")]["FIFO"])

    with open(raw / "summary.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sweep", "value", "sched", "metric", "n", "mean", "ci_lo", "ci_hi",
                    "diff_vs_fifo", "diff_lo", "diff_hi"])
        for key in sorted(g):
            for s in sorted(g[key]):
                for m in METRICS:
                    x = col(g, key, s, m)
                    mu, lo, hi = boot_ci(x, seed=1)
                    if s != "FIFO" and "FIFO" in g[key]:
                        d, dl, dh = paired_diff_ci(x, col(g, key, "FIFO", m), seed=2)
                    else:
                        d = dl = dh = float("nan")
                    w.writerow([key[0], key[1], s, m, len(x), mu, lo, hi, d, dl, dh])

    base = ("baseline", "base")
    mac = {}

    def baseline_table(name, cols):
        lines = ["\\begin{tabular}{l" + "r" * len(cols) + "}", "\\toprule",
                 "Scheduler & " + " & ".join(c[1] for c in cols) + " \\\\", "\\midrule"]
        for s in ALL:
            cells = []
            for m, _ in cols:
                mu, lo, hi = boot_ci(col(g, base, s, m), seed=1)
                cells.append(f"{fnum(mu, m)} [{fnum(lo, m)}, {fnum(hi, m)}]")
            lines.append(f"{s} & " + " & ".join(cells) + " \\\\")
        lines += ["\\bottomrule", "\\end{tabular}"]
        (gen / name).write_text("\n".join(lines) + "\n")

    baseline_table("table_baseline.tex", [("cost_per_job", "Cost/job"), ("mean_wait", "Wait (min)"),
                                          ("deadline_ok", "Deadline success"), ("starved", "Starved")])
    baseline_table("table_tail.tex", [("p95_wait", "P95 wait (min)"), ("p99_wait", "P99 wait (min)"),
                                      ("max_wait", "Max wait (min)"), ("starved_4h", "Wait $>$4\\,h")])
    baseline_table("table_users.tex", [("large_wait", "Large-job wait (min)"), ("light_wait", "Light-user wait (min)"),
                                       ("heavy_wait", "Heavy-user wait (min)"), ("jain_bsd", "Jain")])

    dcols = [("cost_per_job", "cost/job (\\%)", True), ("mean_wait", "wait (min)", False),
             ("deadline_ok", "deadline (pp)", False), ("starved", "starved (pp)", False),
             ("light_wait", "light wait (min)", False)]
    lines = ["\\begin{tabular}{l" + "r" * len(dcols) + "}", "\\toprule",
             "Scheduler & " + " & ".join("$\\Delta$" + c[1] for c in dcols) + " \\\\", "\\midrule"]
    for s in ALL[1:]:
        cells = []
        for m, _, rel in dcols:
            x, y = col(g, base, s, m), col(g, base, "FIFO", m)
            if rel:
                d, lo, hi = boot_ci(100 * (x - y) / y, seed=3)
                cells.append(f"{d:+.1f} [{lo:+.1f}, {hi:+.1f}]")
            else:
                d, lo, hi = paired_diff_ci(x, y, seed=3)
                k = 1 / 60 if m.endswith("wait") else 100
                cells.append(f"{d * k:+.1f} [{lo * k:+.1f}, {hi * k:+.1f}]")
        lines.append(f"{s} & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    (gen / "table_paired.tex").write_text("\n".join(lines) + "\n")

    keys = [k for k in g if k[0] not in ("cost_params", "fleet_scale") and not k[0].startswith("heldout") and not is_baseline_dup(k)]
    lines = ["\\begin{tabular}{lrrrrr}", "\\toprule",
             "Sched. & Min dl. & Max cost & Max starved & Max P95 & Rank$^*$ \\\\", "\\midrule"]
    rank_acc = {s: [] for s in MAIN}
    for k in keys:
        for m, hi_good in (("deadline_ok", True), ("cost_per_job", False), ("mean_wait", False)):
            mus = {s: col(g, k, s, m).mean() for s in MAIN}
            order = sorted(MAIN, key=lambda s: -mus[s] if hi_good else mus[s])
            for i, s in enumerate(order):
                rank_acc[s].append(i + 1)
    worst = {}
    for s in ALL:
        dl = min(col(g, k, s, "deadline_ok").mean() for k in keys)
        cj = max(col(g, k, s, "cost_per_job").mean() for k in keys)
        st = max(col(g, k, s, "starved").mean() for k in keys)
        pw = max(col(g, k, s, "p95_wait").mean() for k in keys)
        worst[s] = (dl, cj, st, pw)
        mr = f"{np.mean(rank_acc[s]):.2f}" if s in rank_acc else "--"
        lines.append(f"{s} & {dl:.3f} & {cj:.3f} & {st:.3f} & {pw / 60:.0f} & {mr} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    (gen / "table_robust.tex").write_text("\n".join(lines) + "\n")

    tables_extra.cost_params(g, gen, mac)
    tables_extra.sanity(raw, gen, mac)
    tables_extra.billing(g, gen, mac)
    tables_extra.billing_window(g, gen, mac)
    tables_extra.tails(g, gen, mac)
    tables_extra.policy_fairness(g, gen, mac)
    tables_extra.factorial(g, gen, mac)
    for gk, tg in ((("deadline_mult", "4.0"), "L"), (("deadline_mode", "scene"), "S")):
        if gk in g and tables_extra.has_grid(g, gk):
            tables_extra.factorial(g, gen, mac, key=gk, tag=tg)
    tables_extra.deadline_mode(g, gen, mac)
    tables_extra.decomposition(g, gen, mac)
    mac["NSCEN"] = len(keys)

    mac["NSEEDS"] = nseeds
    mac["NSEEDSm"] = nseeds - 1
    mac["NRUNS"] = len(rows)
    for s in ALL:
        for m in ("cost_per_job", "mean_wait", "deadline_ok", "starved", "p95_wait", "jain_bsd", "large_wait",
                  "light_wait", "heavy_wait", "wasted_frac", "util", "large_starved", "p99_wait", "max_wait",
                  "starved_4h", "starved_1h", "failures", "retries", "seat_util"):
            mac[f"{s}{m.replace('_', '').replace('4h', 'fourh').replace('1h', 'oneh').replace('p95', 'pnf').replace('p99', 'pnn')}"] = fnum(col(g, base, s, m).mean(), m)
        mac[f"{s}worstdeadline"] = f"{worst[s][0]:.3f}"
    for s in ALL[1:]:
        ratio = 100 * (col(g, base, s, "makespan") / col(g, base, "FIFO", "makespan") - 1)
        d, lo, hi = boot_ci(ratio, seed=4)
        mac[f"{s}makespandiff"] = f"{d:+.1f}"
        mac[f"{s}makespanlo"] = f"{lo:+.1f}"
        mac[f"{s}makespanhi"] = f"{hi:+.1f}"
    for sw in ("load", "fail_mult", "est_sigma", "license_seats", "gpu_price_mult", "deadline_mult"):
        ks = sorted((k for k in g if k[0] == sw), key=lambda k: float(k[1]))
        for i, k in enumerate(ks):
            for s in MAIN:
                for m, short in (("deadline_ok", "deadlineok"), ("cost_per_job", "costperjob"),
                                 ("mean_wait", "meanwait"), ("starved", "starved")):
                    mac[f"{s}{sw.replace('_', '')}{'ABCDE'[i]}{short}"] = fnum(col(g, k, s, m).mean(), m)
    for s in ALL[1:]:
        for m, short, kind in (("cost_per_job", "cost", "rel"), ("mean_wait", "wait", "min"), ("deadline_ok", "deadline", "pp"),
                               ("starved", "starved", "pp"), ("light_wait", "light", "min"), ("heavy_wait", "heavy", "min")):
            x, y = col(g, base, s, m), col(g, base, "FIFO", m)
            if kind == "rel":
                d, lo, hi = boot_ci(100 * (x - y) / y, seed=3)
            else:
                d, lo, hi = paired_diff_ci(x, y, seed=3)
                k = 1 / 60 if kind == "min" else 100
                d, lo, hi = d * k, lo * k, hi * k
            mac[f"{s}d{short}"] = f"{d:+.1f}"
            mac[f"{s}d{short}lo"] = f"{lo:+.1f}"
            mac[f"{s}d{short}hi"] = f"{hi:+.1f}"
    write_macros(gen, mac)

    plt.rcParams.update({"font.size": 7.5, "axes.grid": True, "grid.alpha": .25, "grid.linewidth": .5,
                         "figure.dpi": 150, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.titlesize": 8, "legend.frameon": False})

    def dots(ax, m, scale, xlabel, title, scheds=ALL, key=base, yticks=True):
        for i, s in enumerate(scheds):
            mu, lo, hi = boot_ci(col(g, key, s, m), seed=1)
            ax.errorbar(mu * scale, i, xerr=[[(mu - lo) * scale], [(hi - mu) * scale]], fmt="o", ms=4,
                        color=COL[s], capsize=2, lw=1)
        ax.set_yticks(range(len(scheds)))
        ax.set_yticklabels(scheds)
        ax.tick_params(axis="y", labelleft=yticks)
        ax.set_ylim(len(scheds) - 0.5, -0.5)
        ax.set_xlabel(xlabel)
        ax.set_title(title)
        ax.grid(axis="y", alpha=0)

    fig, axs = plt.subplots(1, 4, figsize=(7.2, 1.9), sharey=True)
    dots(axs[0], "cost_per_job", 1, "price units", "Cost per job")
    dots(axs[1], "mean_wait", 1 / 60, "minutes", "Mean wait", yticks=False)
    dots(axs[2], "deadline_ok", 1, "fraction", "Deadline success", yticks=False)
    dots(axs[3], "starved", 1, "fraction", "Wait over 2 h", yticks=False)
    fig.tight_layout()
    savefig(fig, figdir, "fig_baseline")

    fig, ax = plt.subplots(figsize=(3.4, 2.7))
    for s in ALL:
        cx = boot_ci(col(g, base, s, "cost_per_job"), seed=1)
        dy = boot_ci(col(g, base, s, "deadline_ok"), seed=1)
        ax.errorbar(cx[0], dy[0], xerr=[[cx[0] - cx[1]], [cx[2] - cx[0]]], yerr=[[dy[0] - dy[1]], [dy[2] - dy[0]]],
                    fmt="o", color=COL[s], capsize=2, ms=4, lw=0.9)
        ax.annotate(s, (cx[0], dy[0]), textcoords="offset points", xytext=(5, 4), fontsize=6.5, color=COL[s])
    ax.set_xlabel("cost per job (price units)")
    ax.set_ylabel("deadline success")
    fig.tight_layout()
    savefig(fig, figdir, "fig_tradeoff")

    names = {"load": "offered load", "fail_mult": "failure-rate multiplier", "est_sigma": "estimate error (log sd)",
             "license_seats": "license seats", "gpu_price_mult": "GPU price multiplier",
             "deadline_mult": "deadline slack multiplier"}
    ms = [("deadline_ok", 1, "deadline success"), ("cost_per_job", 1, "cost per job"), ("mean_wait", 1 / 60, "mean wait (min)")]

    def sweep_fig(name, sweeps):
        fig, axs = plt.subplots(len(sweeps), len(ms), figsize=(7.2, 1.75 * len(sweeps) + 0.3), squeeze=False)
        for i, sw in enumerate(sweeps):
            ks = sorted((k for k in g if k[0] == sw), key=lambda k: float(k[1]))
            xs = [float(k[1]) for k in ks]
            for j, (m, sc, yl) in enumerate(ms):
                ax = axs[i][j]
                for s in MAIN:
                    ys = np.array([boot_ci(col(g, k, s, m), n_boot=1000, seed=1) for k in ks])
                    ax.plot(xs, ys[:, 0] * sc, "-o", ms=2.5, lw=1, color=COL[s], label=s)
                    ax.fill_between(xs, ys[:, 1] * sc, ys[:, 2] * sc, color=COL[s], alpha=.12, lw=0)
                ax.set_xlabel(names[sw])
                ax.set_ylabel(yl)
        h, lab = axs[0][0].get_legend_handles_labels()
        fig.legend(h, lab, loc="upper center", ncol=5, fontsize=7)
        fig.tight_layout(rect=(0, 0, 1, 0.95))
        savefig(fig, figdir, name)

    sweep_fig("fig_sweeps_a", ["load", "fail_mult", "est_sigma"])
    sweep_fig("fig_sweeps_b", ["license_seats", "gpu_price_mult", "deadline_mult"])

    tables_extra.cost_frontier_fig(g, plt, savefig, figdir, COL)
    tables_extra.factorial_fig(g, plt, savefig, figdir)
    tables_extra.utilization(g, gen, mac, plt, savefig, figdir, COL)
    tables_extra.fleet_scale(g, gen, mac, plt, savefig, figdir, COL)
    fz = json.load(open(ROOT / "results" / "tuning" / "frozen.json"))
    tables_rdb.all_rdb(g, gen, mac, plt, savefig, figdir, is_baseline_dup, fz["budget_ratio"])
    rr = ROOT / "results" / "real_renders" / "renders.csv"
    if rr.exists():
        render_analysis.run(rr, gen, mac, raw, plt, savefig, figdir)
    for k, v in fz["params"].items():
        mac["Fz" + k.replace("rdb_", "").replace("_", "")] = f"{v:g}"
    mac["Fzbudget"] = f"{fz["budget_ratio"]:.2f}"
    mac["Fzfeasible"] = str(fz["feasible_configs"])
    mac["Fzconfigs"] = str(fz["configs"])
    write_macros(gen, mac)

    fig, axs = plt.subplots(1, 3, figsize=(7.2, 1.9), sharey=True)
    ms3 = (("under_wait", "Users under their share"), ("over_wait", "Users over their share"),
           ("large_wait", "Largest 20% of jobs"))
    for i, (ax, (m, t)) in enumerate(zip(axs, ms3)):
        dots(ax, m, 1 / 60, "mean wait (min)", t, scheds=MAIN, yticks=(i == 0))
    fig.tight_layout()
    savefig(fig, figdir, "fig_fairness")
    print("done", nseeds, "seeds")


if __name__ == "__main__":
    main()
