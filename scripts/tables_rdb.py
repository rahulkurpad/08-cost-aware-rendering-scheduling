"""Tables, macros and figures for RDB: held-out comparison with every baseline, ablations, budget
frontier, billing models, robustness across scenarios and larger fleets."""
import numpy as np

from rendersched.stats import boot_ci, paired_diff_ci

BASE = ("heldout", "base")
SWEEP_BASE = ("baseline", "base")
GRID_NAMES = ["FIFO", "COSTGREEDY", "COST", "SJF", "SJF-CHEAP", "SJF-COST",
              "DEADLINE", "EDF-CHEAP", "EDF-COST", "FAIR", "FAIR-CHEAP", "FAIR-COST"]
LABEL = {"FIFO": "FIFO / fastest", "COST": "FIFO / cost-aware",
         "SJF": "SJF / fastest", "SJF-CHEAP": "SJF / cheapest", "SJF-COST": "SJF / cost-aware",
         "DEADLINE": "EDF / fastest", "EDF-CHEAP": "EDF / cheapest", "EDF-COST": "EDF / cost-aware",
         "FAIR": "FAIR / fastest", "FAIR-CHEAP": "FAIR / cheapest", "FAIR-COST": "FAIR / cost-aware",
         "COSTGREEDY": "FIFO / cheapest"}
ABL = [("RDB-noRes", "no reservations"), ("RDB-noRisk", "deterministic feasibility"),
       ("RDB-fixLam", "fixed $\\lambda$ (no controller)"), ("RDB-noSigma", "fixed $\\sigma$"),
       ("RDB-FIFO", "FIFO order"), ("RDB-W", "window marginal cost"), ("RDB-A", "zero marginal cost")]
MIN = 1 / 60


def col(g, key, sched, metric):
    d = g[key][sched]
    return np.array([d[s][metric] for s in sorted(d)])


def pd(g, key, a, b, m, k=1.0, rel=False, seed=5):
    x, y = col(g, key, a, m), col(g, key, b, m)
    if rel:
        return boot_ci(100 * (x - y) / y, seed=seed)
    return tuple(v * k for v in paired_diff_ci(x, y, seed=seed))


def f(ci, fm="+.1f"):
    return f"{ci[0]:{fm}} [{ci[1]:{fm}}, {ci[2]:{fm}}]"


def put(mac, name, ci, fm="+.1f"):
    for tag, v in zip(("", "lo", "hi"), ci):
        mac[f"{name}{tag}"] = f"{v:{fm}}"


def write(gen, name, lines):
    (gen / name).write_text("\n".join(lines) + "\n")


CMP = [("cost_per_job", "cost (\\%)", 1, True), ("deadline_ok", "dl.\\ (pp)", 100, False),
       ("mean_wait", "wait (min)", MIN, False), ("p99_wait", "P99 (min)", MIN, False),
       ("max_wait", "max (min)", MIN, False), ("under_wait", "under-share (min)", MIN, False)]


def main_table(g, gen, mac):
    """RDB minus each baseline, paired over evaluation seeds."""
    lines = ["\\begin{tabular}{l" + "r" * len(CMP) + "}", "\\toprule",
             "RDB $-$ baseline & " + " & ".join("$\\Delta$" + c[1] for c in CMP) + " \\\\", "\\midrule"]
    wins = 0
    for b in GRID_NAMES:
        cells = []
        for m, _, k, rel in CMP:
            ci = pd(g, BASE, "RDB", b, m, k=k, rel=rel)
            cells.append(f(ci))
            put(mac, f"R{b.replace('-', '')}{m.replace('_', '')}", ci)
        c_ci = pd(g, BASE, "RDB", b, "cost_per_job", rel=True)
        d_ci = pd(g, BASE, "RDB", b, "deadline_ok", k=100)
        wins += c_ci[2] < 0 and d_ci[1] > 0
        lines.append(f"{LABEL[b]} & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_rdb_main.tex", lines)
    mac["RDBdominates"] = str(wins)
    abs_cols = [("cost_per_job", ".3f", 1), ("deadline_ok", ".3f", 1), ("mean_wait", ".1f", MIN),
                ("p99_wait", ".0f", MIN), ("max_wait", ".0f", MIN), ("util_up_arr", ".2f", 1),
                ("under_wait", ".1f", MIN), ("over_wait", ".1f", MIN), ("starved_4h", ".3f", 1),
                ("spend_ratio", ".3f", 1), ("mean_late", ".1f", MIN), ("dl_large", ".3f", 1),
                ("dl_light", ".3f", 1), ("rdb_lambda_end", ".0f", 1), ("lease_busy_frac", ".2f", 1)]
    for s in ["RDB", "DEADLINE", "EDF-COST", "SJF-COST", "COST", "FIFO", "SJF", "FAIR", "RDB-A", "RDB-W"]:
        for m, fm, k in abs_cols:
            mac[f"A{s.replace('-', '')}{m.replace('_', '')}"] = f"{col(g, BASE, s, m).mean() * k:{fm}}"


def abs_table(g, gen):
    cols = [("cost_per_job", "Cost/job", ".3f", 1), ("deadline_ok", "Dl.", ".3f", 1),
            ("mean_wait", "Wait", ".1f", MIN), ("p99_wait", "P99", ".0f", MIN), ("max_wait", "Max", ".0f", MIN),
            ("util_up_arr", "Util.", ".2f", 1), ("under_wait", "Under", ".1f", MIN), ("over_wait", "Over", ".1f", MIN)]
    lines = ["\\begin{tabular}{l" + "r" * len(cols) + "}", "\\toprule",
             "Policy & " + " & ".join(c[1] for c in cols) + " \\\\", "\\midrule"]
    for s in GRID_NAMES + ["RDB"]:
        if s == "RDB":
            lines.append("\\midrule")
        cells = [f"{col(g, BASE, s, m).mean() * k:{fm}}" for m, _, fm, k in cols]
        lines.append(f"{'RDB (frozen)' if s == 'RDB' else LABEL[s]} & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_rdb_abs.tex", lines)


def ablation_table(g, gen, mac):
    cols = CMP[:4] + [("util_up_arr", "util.", 1, False)]
    lines = ["\\begin{tabular}{l" + "r" * len(cols) + "}", "\\toprule",
             "Variant $-$ RDB & " + " & ".join("$\\Delta$" + c[1] for c in cols) + " \\\\", "\\midrule"]
    for v, lab in ABL:
        cells = []
        for m, _, k, rel in cols:
            ci = pd(g, BASE, v, "RDB", m, k=k, rel=rel)
            cells.append(f(ci, "+.2f" if m == "util_up_arr" else "+.1f"))
            put(mac, f"Ab{v.replace('-', '')}{m.replace('_', '')}", ci, "+.2f" if m == "util_up_arr" else "+.1f")
        lines.append(f"{lab} & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_rdb_abl.tex", lines)


def budget_table(g, gen, mac, frozen_b):
    keys = sorted([k for k in g if k[0] == "heldout_budget"] + [BASE], key=lambda k: float(k[1]) if k != BASE else frozen_b)
    lines = ["\\begin{tabular}{rrrrrr}", "\\toprule",
             "$b$ & Spend ratio & Cost/job & Dl. & Wait (min) & P99 (min) \\\\", "\\midrule"]
    pts = []
    for k in keys:
        b = frozen_b if k == BASE else float(k[1])
        v = [col(g, k, "RDB", m).mean() for m in ("spend_ratio", "cost_per_job", "deadline_ok", "mean_wait", "p99_wait")]
        pts.append((b, k))
        lines.append(f"{b:.2f}{'$^\\dagger$' if k == BASE else ''} & {v[0]:.3f} & {v[1]:.3f} & {v[2]:.3f} & {v[3] / 60:.1f} & {v[4] / 60:.0f} \\\\")
        tag = "ABCDE"[len(pts) - 1]
        mac[f"Bud{tag}b"] = f"{b:.2f}"
        mac[f"Bud{tag}spend"] = f"{v[0]:.3f}"
        mac[f"Bud{tag}dl"] = f"{v[2]:.3f}"
        mac[f"Bud{tag}cost"] = f"{v[1]:.3f}"
        mac[f"Bud{tag}wait"] = f"{v[3] / 60:.1f}"
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_rdb_budget.tex", lines)
    return pts


def billing_table(g, gen, mac):
    scheds = ["FIFO", "DEADLINE", "COST", "EDF-COST", "RDB", "RDB-W", "RDB-A"]
    lk = sorted((k for k in g if k[0] == "heldout_lease"), key=lambda k: float(k[1]))
    cols = [("Busy", BASE, "cost_per_job"), ("Lease 15\\,min", lk[0], "cost_job_lease"),
            ("Lease 1\\,h", BASE, "cost_job_lease"), ("Lease 4\\,h", lk[1], "cost_job_lease"),
            ("Always on", BASE, "cost_job_win100")]
    lines = ["\\begin{tabular}{l" + "r" * len(cols) + "r}", "\\toprule",
             "Change from FIFO (\\%) & " + " & ".join(c[0] for c in cols) + " & Dl. (1\\,h) \\\\", "\\midrule"]
    for s in scheds[1:]:
        cells = []
        for name, key, m in cols:
            if s not in g[key]:
                cells.append("--")
                continue
            ci = pd(g, key, s, "FIFO", m, rel=True)
            cells.append(f"{ci[0]:+.1f}")
            put(mac, f"Bill{s.replace('-', '')}{name.replace(' ', '').replace('\\,', '')}", ci)
        dl = col(g, BASE, s, "deadline_ok").mean()
        lines.append(f"{LABEL.get(s, s)} & " + " & ".join(cells) + f" & {dl:.3f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_rdb_bill.tex", lines)
    for key, tag in ((lk[0], "A"), (BASE, "B"), (lk[1], "C")):
        for s in ("RDB", "RDB-W", "EDF-COST", "FIFO"):
            if s in g[key]:
                mac[f"Lease{tag}{s.replace('-', '')}busyfrac"] = f"{col(g, key, s, 'lease_busy_frac').mean():.2f}"


def robust_table(g, gen, mac, is_dup):
    keys = [k for k in g if k[0] not in ("cost_params", "fleet_scale") and not k[0].startswith("heldout")
            and not is_dup(k) and "RDB" in g[k]]
    rows = []
    for b in ("DEADLINE", "EDF-COST", "COST", "FIFO"):
        cheaper = higher = 0
        dmin = cmax = None
        for k in keys:
            c = pd(g, k, "RDB", b, "cost_per_job", rel=True)
            d = pd(g, k, "RDB", b, "deadline_ok", k=100)
            cheaper += c[2] < 0
            higher += d[1] > 0
            dmin = d[0] if dmin is None else min(dmin, d[0])
            cmax = c[0] if cmax is None else max(cmax, c[0])
        rows.append((b, cheaper, higher, dmin, cmax))
        mac[f"Rob{b.replace('-', '')}cheaper"] = str(cheaper)
        mac[f"Rob{b.replace('-', '')}higher"] = str(higher)
        mac[f"Rob{b.replace('-', '')}dmin"] = f"{dmin:+.1f}"
        mac[f"Rob{b.replace('-', '')}cmax"] = f"{cmax:+.1f}"
    mac["RobN"] = str(len(keys))
    lines = ["\\begin{tabular}{lrrrr}", "\\toprule",
             "RDB against & Cheaper$^a$ & Higher dl.$^a$ & Worst $\\Delta$dl.\\ (pp) & Worst $\\Delta$cost (\\%) \\\\", "\\midrule"]
    for b, c, h, dm, cm in rows:
        lines.append(f"{LABEL[b]} & {c}/{len(keys)} & {h}/{len(keys)} & {dm:+.1f} & {cm:+.1f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_rdb_robust.tex", lines)
    # per-scenario detail against EDF-COST
    det = ["\\begin{tabular}{llrrr}", "\\toprule", "Sweep & Value & $\\Delta$cost (\\%) & $\\Delta$dl.\\ (pp) & $\\Delta$wait (min) \\\\", "\\midrule"]
    for k in sorted(keys):
        c = pd(g, k, "RDB", "EDF-COST", "cost_per_job", rel=True)
        d = pd(g, k, "RDB", "EDF-COST", "deadline_ok", k=100)
        w = pd(g, k, "RDB", "EDF-COST", "mean_wait", k=MIN)
        det.append(f"{k[0].replace('_', ' ')} & {k[1]} & {f(c)} & {f(d)} & {f(w)} \\\\")
    det += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_rdb_scen.tex", det)


def fleet_table(g, gen, mac):
    keys = [BASE] + sorted((k for k in g if k[0] == "heldout_fleet"), key=lambda k: int(k[1]))
    scheds = ["DEADLINE", "EDF-COST", "SJF-COST", "COST", "RDB", "RDB-noRes", "RDB-A"]
    lines = ["\\begin{tabular}{l" + "rrr" * len(keys) + "}", "\\toprule",
             "Workers & " + " & ".join(f"\\multicolumn{{3}}{{c}}{{{12 * (1 if k == BASE else int(k[1]))}}}" for k in keys) + " \\\\",
             "Policy & " + " & ".join("Dl. & Wait & $\\Delta$c" for _ in keys) + " \\\\", "\\midrule"]
    for s in scheds:
        cells = []
        for i, k in enumerate(keys):
            if s not in g[k]:
                cells += ["--"] * 3
                continue
            dl = col(g, k, s, "deadline_ok").mean()
            w = col(g, k, s, "mean_wait").mean() / 60
            c = pd(g, k, s, "FIFO", "cost_per_job", rel=True)
            cells += [f"{dl:.2f}", f"{w:.0f}", f"{c[0]:+.1f}"]
            mac[f"Fl{s.replace('-', '')}{'ABC'[i]}dl"] = f"{dl:.3f}"
            mac[f"Fl{s.replace('-', '')}{'ABC'[i]}wait"] = f"{w:.0f}"
            mac[f"Fl{s.replace('-', '')}{'ABC'[i]}cost"] = f"{c[0]:+.1f}"
        lines.append(f"{LABEL.get(s, s)} & " + " & ".join(cells) + " \\\\")
    lines += ["\\midrule", "\\multicolumn{%d}{l}{RDB $-$ EDF / cost-aware, paired: $\\Delta$cost (\\%%), $\\Delta$dl.\\ (pp)} \\\\" % (1 + 3 * len(keys))]
    cells = []
    for i, k in enumerate(keys):
        c = pd(g, k, "RDB", "EDF-COST", "cost_per_job", rel=True)
        d = pd(g, k, "RDB", "EDF-COST", "deadline_ok", k=100)
        put(mac, f"FlRvE{'ABC'[i]}cost", c)
        put(mac, f"FlRvE{'ABC'[i]}dl", d)
        cells += [f"{c[0]:+.1f}", f"{d[0]:+.1f}", ""]
    lines.append(" & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_rdb_fleet.tex", lines)


def frontier_fig(g, plt, savefig, figdir, budget_pts):
    fig, ax = plt.subplots(figsize=(3.45, 2.9))
    cmap = {"FIFO": "#555555", "SJF": "#0072B2", "EDF": "#D55E00", "FAIR": "#CC79A7"}
    mk = {"fastest": "s", "cheapest": "^", "cost-aware": "o"}
    for s in GRID_NAMES:
        o, r = LABEL[s].split(" / ")
        x, y = col(g, BASE, s, "cost_per_job").mean(), col(g, BASE, s, "deadline_ok").mean()
        ax.plot(x, y, mk[r], color=cmap[o], ms=4.5, mfc="white" if r == "cheapest" else cmap[o])
    xs, ys = [], []
    for b, k in budget_pts:
        xs.append(col(g, k, "RDB", "cost_per_job").mean())
        ys.append(col(g, k, "RDB", "deadline_ok").mean())
    ax.plot(xs, ys, "-*", color="#009E73", ms=7, lw=1, label="RDB, budget sweep")
    for i in (0, len(budget_pts) - 1):
        ax.annotate(f"b={budget_pts[i][0]:.2f}", (xs[i], ys[i]), textcoords="offset points",
                    xytext=(6, -10 if i == 0 else 4), fontsize=5.5, color="#009E73")
    for o, c in cmap.items():
        ax.plot([], [], "s", color=c, label=o, ms=4)
    for r, m in mk.items():
        ax.plot([], [], m, color="k", mfc="white" if r == "cheapest" else "k", label=r, ms=4)
    ax.set_xlabel("cost per job (busy-time billing)")
    ax.set_ylabel("deadline success")
    ax.legend(fontsize=5.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.22), frameon=False)
    fig.tight_layout()
    savefig(fig, figdir, "fig_rdb_frontier")


def all_rdb(g, gen, mac, plt, savefig, figdir, is_dup, frozen_b):
    if "RDB" not in g[BASE]:
        return
    main_table(g, gen, mac)
    abs_table(g, gen)
    ablation_table(g, gen, mac)
    pts = budget_table(g, gen, mac, frozen_b)
    billing_table(g, gen, mac)
    robust_table(g, gen, mac, is_dup)
    fleet_table(g, gen, mac)
    frontier_fig(g, plt, savefig, figdir, pts)
