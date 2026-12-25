"""Tables and figure for COST parameters, billing sensitivity, the size-independent deadline variant and the COST decomposition."""
import numpy as np

from rendersched.stats import boot_ci, paired_diff_ci

ALL = ["FIFO", "SJF", "DEADLINE", "COST", "FAIR", "COSTGREEDY"]
MAIN = ALL[:5]
CLASSES = ("CPU", "OPENCL", "CUDA", "OPTIX")
BASE = ("baseline", "base")


def col(g, key, sched, metric):
    d = g[key][sched]
    return np.array([d[s][metric] for s in sorted(d)])


def fmt(ci, f):
    return f"{ci[0]:{f}} [{ci[1]:{f}}, {ci[2]:{f}}]"


def put(mac, name, ci, f):
    for tag, v in zip(("", "lo", "hi"), ci):
        mac[f"{name}{tag}"] = f"{v:{f}}"


def write(gen, name, lines):
    (gen / name).write_text("\n".join(lines) + "\n")


def rel_ci(g, key, sched, m, seed=3):
    x, y = col(g, key, sched, m), col(g, BASE, "FIFO", m)
    return boot_ci(100 * (x - y) / y, seed=seed)


def diff_ci(g, key, sched, m, k, seed=3):
    d = paired_diff_ci(col(g, key, sched, m), col(g, BASE, "FIFO", m), seed=seed)
    return tuple(v * k for v in d)


def cost_params(g, gen, mac):
    keys = sorted(k for k in g if k[0] == "cost_params")
    if not keys:
        return
    lines = ["\\begin{tabular}{lrrr}", "\\toprule",
             "$(\\tau,\\theta)$ & $\\Delta$cost/job (\\%) & $\\Delta$wait (min) & $\\Delta$deadline (pp) \\\\", "\\midrule"]
    for i, k in enumerate(keys):
        lab = k[1].replace("tau=", "").replace("theta=", "")
        c = (fmt(rel_ci(g, k, "COST", "cost_per_job"), "+.1f"), fmt(diff_ci(g, k, "COST", "mean_wait", 1 / 60), "+.1f"),
             fmt(diff_ci(g, k, "COST", "deadline_ok", 100), "+.1f"))
        lines.append(f"({lab}) & {c[0]} & {c[1]} & {c[2]} \\\\")
        put(mac, f"CP{'ABCDE'[i]}cost", rel_ci(g, k, "COST", "cost_per_job"), "+.1f")
        put(mac, f"CP{'ABCDE'[i]}wait", diff_ci(g, k, "COST", "mean_wait", 1 / 60), "+.1f")
        put(mac, f"CP{'ABCDE'[i]}deadline", diff_ci(g, k, "COST", "deadline_ok", 100), "+.1f")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_costparams.tex", lines)


def cost_frontier_fig(g, plt, savefig, figdir, col_map):
    keys = sorted(k for k in g if k[0] == "cost_params")
    if not keys:
        return
    fig, ax = plt.subplots(figsize=(3.4, 3.1))
    marks = "o^vD<>"
    for k, mk in zip(keys, marks):
        cx = boot_ci(col(g, k, "COST", "cost_per_job"), seed=1)
        dy = boot_ci(col(g, k, "COST", "deadline_ok"), seed=1)
        lab = "COST (" + k[1].replace("tau=", "").replace("theta=", "") + ")"
        ax.errorbar(cx[0], dy[0], xerr=[[cx[0] - cx[1]], [cx[2] - cx[0]]], yerr=[[dy[0] - dy[1]], [dy[2] - dy[0]]],
                    fmt=mk, color=col_map["COST"], capsize=1.5, ms=4, lw=0.7, label=lab, mfc="white" if mk != "o" else None)
    for s in ("FIFO", "SJF", "DEADLINE", "FAIR"):
        cx = boot_ci(col(g, BASE, s, "cost_per_job"), seed=1)
        dy = boot_ci(col(g, BASE, s, "deadline_ok"), seed=1)
        ax.errorbar(cx[0], dy[0], xerr=[[cx[0] - cx[1]], [cx[2] - cx[0]]], yerr=[[dy[0] - dy[1]], [dy[2] - dy[0]]],
                    fmt="s", color=col_map[s], label=s, capsize=1.5, ms=4, lw=0.7)
    ax.set_xlabel("cost per job (price units)")
    ax.set_ylabel("deadline success")
    ax.legend(fontsize=5.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.2), frameon=False)
    fig.tight_layout()
    savefig(fig, figdir, "fig_costfrontier")


def billing(g, gen, mac):
    metrics = (("cost_per_job", "zero"), ("cost_job_idle50", "half"), ("cost_job_idle100", "full"))
    lines = ["\\begin{tabular}{lrrr}", "\\toprule",
             "Scheduler & Idle billed 0\\% & Idle billed 50\\% & Idle billed 100\\% \\\\", "\\midrule",
             "\\multicolumn{4}{l}{Mean cost per job (price units)} \\\\"]
    for s in ALL:
        lines.append(f"{s} & " + " & ".join(f"{col(g, BASE, s, m).mean():.3f}" for m, _ in metrics) + " \\\\")
    lines += ["\\midrule", "\\multicolumn{4}{l}{Change from FIFO in cost per job, \\% [95\\% CI]} \\\\"]
    for s in ALL[1:]:
        cis = [rel_ci(g, BASE, s, m) for m, _ in metrics]
        lines.append(f"{s} & " + " & ".join(fmt(c, "+.1f") for c in cis) + " \\\\")
        for (m, tag), c in zip(metrics, cis):
            put(mac, f"{s}bill{tag}", c, "+.1f")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_billing.tex", lines)


def deadline_mode(g, gen, mac):
    dm = ("deadline_mode", "scene")
    if dm not in g:
        return
    lines = ["\\begin{tabular}{lrrrr}", "\\toprule",
             "Scheduler & Dl. prop. & Dl. indep. & Wait & $\\Delta$cost (\\%) \\\\", "\\midrule"]
    for s in MAIN:
        dl0, dl1 = col(g, BASE, s, "deadline_ok").mean(), col(g, dm, s, "deadline_ok").mean()
        wt = col(g, dm, s, "mean_wait").mean() / 60
        if s == "FIFO":
            cc = "--"
        else:
            x, y = col(g, dm, s, "cost_per_job"), col(g, dm, "FIFO", "cost_per_job")
            ci = boot_ci(100 * (x - y) / y, seed=3)
            cc = f"{ci[0]:+.1f}"
            put(mac, f"{s}dmcost", ci, "+.1f")
        lines.append(f"{s} & {dl0:.3f} & {dl1:.3f} & {wt:.1f} & {cc} \\\\")
        mac[f"{s}dmdeadline"] = f"{dl1:.3f}"
        mac[f"{s}dmwait"] = f"{wt:.1f}"
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_dlmode.tex", lines)


def decomposition(g, gen, mac):
    def parts(s):
        ref = {m: col(g, BASE, "FIFO", m) for m in ("cost_per_job", "busy_per_job", "price_per_busy_s", "wasted_job")}
        cur = {m: col(g, BASE, s, m) for m in ref}
        logs = [100 * np.log(cur[m] / ref[m]) for m in ("cost_per_job", "busy_per_job", "price_per_busy_s")]
        cls = [1000 * (col(g, BASE, s, f"costjob_{c}") - col(g, BASE, "FIFO", f"costjob_{c}")) for c in CLASSES]
        waste = 1000 * (cur["wasted_job"] - ref["wasted_job"])
        return logs, cls, waste

    a, b = parts("COST"), parts("COSTGREEDY")
    lines = ["\\begin{tabular}{lrr}", "\\toprule", "Change from FIFO & COST & COSTGREEDY \\\\", "\\midrule",
             "\\multicolumn{3}{l}{Log-percent; the last two rows sum to the first} \\\\"]
    names = ("Cost per job", "Busy seconds per job", "Price per busy second")
    tags = ("total", "busy", "price")
    for n, t, x, y in zip(names, tags, a[0], b[0]):
        cx, cy = boot_ci(x, seed=5), boot_ci(y, seed=5)
        lines.append(f"\\quad {n} & {fmt(cx, '+.1f')} & {fmt(cy, '+.1f')} \\\\")
        put(mac, f"COSTdec{t}", cx, "+.1f")
        put(mac, f"COSTGREEDYdec{t}", cy, "+.1f")
    lines += ["\\midrule", "\\multicolumn{3}{l}{Cost per 1000 jobs by machine class, price units} \\\\"]
    for c, x, y in zip(CLASSES, a[1], b[1]):
        cx, cy = boot_ci(x, seed=5), boot_ci(y, seed=5)
        lines.append(f"\\quad {c} & {fmt(cx, '+.0f')} & {fmt(cy, '+.0f')} \\\\")
        put(mac, f"COSTdec{c}", cx, "+.0f")
    cx, cy = boot_ci(a[2], seed=5), boot_ci(b[2], seed=5)
    lines.append(f"\\quad of which failed attempts & {fmt(cx, '+.0f')} & {fmt(cy, '+.0f')} \\\\")
    put(mac, "COSTdecwaste", cx, "+.0f")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_decomp.tex", lines)
    shares = {}
    for c, x in zip(CLASSES, a[1]):
        shares[c] = float(np.mean(x))
    mac["COSTdecoptixsign"] = "+" if shares["OPTIX"] > 0 else "-"


# ---------------------------------------------------------------- order x machine-rule factorial
from rendersched.schedulers import ALIAS_OF, GRID, GRID_ORDERS, GRID_RULES

RULE_LABEL = {"FAST": "fastest", "CHEAP": "cheapest", "COST": "cost-aware"}


def cell_name(order, rule):
    n = f"{order}-{rule}"
    return ALIAS_OF.get(n, n)


def has_grid(g, key):
    return all(cell_name(o, r) in g[key] for o in GRID_ORDERS for r in GRID_RULES)


def _paired(g, key, a, b, m, rel=False, k=1.0, seed=3):
    x, y = col(g, key, a, m), col(g, key, b, m)
    if rel:
        return boot_ci(100 * (x - y) / y, seed=seed)
    return tuple(v * k for v in paired_diff_ci(x, y, seed=seed))


def factorial(g, gen, mac, key=BASE, tag="F"):
    """Cells are compared with FIFO-FAST (the FIFO scheduler); rule effects are paired within an order."""
    ref = "FIFO"
    lines = ["\\begin{tabular}{llrrr}", "\\toprule",
             "Order & Machine rule & $\\Delta$cost/job (\\%) & $\\Delta$wait (min) & $\\Delta$deadline (pp) \\\\", "\\midrule"]
    for o in GRID_ORDERS:
        for r in GRID_RULES:
            n = cell_name(o, r)
            if n == ref:
                lines.append(f"{o} & {RULE_LABEL[r]} & 0 & 0 & 0 \\\\")
                continue
            c = (_paired(g, key, n, ref, "cost_per_job", rel=True), _paired(g, key, n, ref, "mean_wait", k=1 / 60),
                 _paired(g, key, n, ref, "deadline_ok", k=100))
            lines.append(f"{o} & {RULE_LABEL[r]} & " + " & ".join(f"{x[0]:+.1f}" for x in c) + " \\\\")
        if o != GRID_ORDERS[-1]:
            lines.append("\\addlinespace")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, f"table_factorial{'' if tag == 'F' else tag}.tex", lines)

    lines = ["\\begin{tabular}{lrrrr}", "\\toprule",
             "Order & cost-aware $-$ fastest: & & & cheapest $-$ fastest: \\\\",
             " & $\\Delta$cost (\\%) & $\\Delta$wait (min) & $\\Delta$deadline (pp) & $\\Delta$cost (\\%) \\\\", "\\midrule"]
    eff = {}
    for o in GRID_ORDERS:
        f, cst, chp = cell_name(o, "FAST"), cell_name(o, "COST"), cell_name(o, "CHEAP")
        c = (_paired(g, key, cst, f, "cost_per_job", rel=True), _paired(g, key, cst, f, "mean_wait", k=1 / 60),
             _paired(g, key, cst, f, "deadline_ok", k=100), _paired(g, key, chp, f, "cost_per_job", rel=True))
        lines.append(f"{o} & " + " & ".join(fmt(x, "+.1f") for x in c) + " \\\\")
        for nm, x in zip(("cost", "wait", "dl", "cheap"), c):
            put(mac, f"{tag}{o}{nm}", x, "+.1f")
        eff[o] = c
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, f"table_ruleeffect{'' if tag == 'F' else tag}.tex", lines)
    # interaction: does the cost-aware effect on wait / deadline success depend on the order?
    for o in GRID_ORDERS[1:]:
        for nm, m, k in (("wait", "mean_wait", 1 / 60), ("dl", "deadline_ok", 100), ("cost", "cost_per_job", 1.0)):
            def eff_vec(oo):
                a, b = cell_name(oo, "COST"), cell_name(oo, "FAST")
                x, y = col(g, key, a, m), col(g, key, b, m)
                return 100 * (x - y) / y if m == "cost_per_job" else (x - y) * k
            d = eff_vec(o) - eff_vec("FIFO")
            put(mac, f"{tag}int{o}{nm}", boot_ci(d, seed=7), "+.1f")
    # main effects (averaged over the other factor)
    for r in ("COST", "CHEAP"):
        for nm, m, k in (("cost", "cost_per_job", 1.0), ("wait", "mean_wait", 1 / 60), ("dl", "deadline_ok", 100)):
            vs = []
            for o in GRID_ORDERS:
                a, b = cell_name(o, r), cell_name(o, "FAST")
                x, y = col(g, key, a, m), col(g, key, b, m)
                vs.append(100 * (x - y) / y if m == "cost_per_job" else (x - y) * k)
            put(mac, f"{tag}main{r}{nm}", boot_ci(np.mean(vs, axis=0), seed=8), "+.1f")
    for o in GRID_ORDERS[1:]:
        for nm, m, k in (("cost", "cost_per_job", 1.0), ("wait", "mean_wait", 1 / 60), ("dl", "deadline_ok", 100)):
            vs = []
            for r in GRID_RULES:
                a, b = cell_name(o, r), cell_name("FIFO", r)
                x, y = col(g, key, a, m), col(g, key, b, m)
                vs.append(100 * (x - y) / y if m == "cost_per_job" else (x - y) * k)
            put(mac, f"{tag}mainorder{o}{nm}", boot_ci(np.mean(vs, axis=0), seed=9), "+.1f")
    return eff


def factorial_fig(g, plt, savefig, figdir, key=BASE):
    panels = [("cost_per_job", "Cost per job (change, %)", True, 1.0, "+.1f"),
              ("mean_wait", "Mean wait (min)", False, 1 / 60, ".0f"),
              ("deadline_ok", "Deadline success", False, 1.0, ".2f")]
    fig, axs = plt.subplots(1, 3, figsize=(7.2, 2.0))
    for ax, (m, title, rel, k, f) in zip(axs, panels):
        z = np.zeros((len(GRID_ORDERS), len(GRID_RULES)))
        ref = col(g, key, "FIFO", m).mean()
        for i, o in enumerate(GRID_ORDERS):
            for j, r in enumerate(GRID_RULES):
                x = col(g, key, cell_name(o, r), m)
                z[i, j] = (100 * (x - col(g, key, "FIFO", m)) / col(g, key, "FIFO", m)).mean() if rel else x.mean() * k
        im = ax.imshow(z, cmap="viridis_r" if m != "deadline_ok" else "viridis", aspect="auto")
        ax.set_xticks(range(3))
        ax.set_xticklabels([RULE_LABEL[r] for r in GRID_RULES], fontsize=6.5)
        ax.set_yticks(range(4))
        ax.set_yticklabels(GRID_ORDERS, fontsize=6.5)
        ax.set_title(title, fontsize=7.5)
        lo, hi = z.min(), z.max()
        for i in range(4):
            for j in range(3):
                dark = (z[i, j] - lo) / (hi - lo + 1e-12)
                dark = dark if m == "deadline_ok" else 1 - dark
                ax.text(j, i, format(z[i, j], f), ha="center", va="center", fontsize=6.5,
                        color="white" if dark < 0.5 else "black")
        ax.grid(False)
    fig.tight_layout()
    savefig(fig, figdir, "fig_factorial")


# ---------------------------------------------------------------- realized utilization, windowed billing, tails, fairness, scale
def utilization(g, gen, mac, plt, savefig, figdir, col_map):
    lines = ["\\begin{tabular}{lrrr}", "\\toprule",
             "Scheduler & Busy / up time, arrivals & Service / up time, arrivals & Busy / up time, whole run \\\\", "\\midrule"]
    for s in ALL:
        c = [col(g, BASE, s, m).mean() for m in ("util_up_arr", "rho_svc", "util_up_all")]
        lines.append(f"{s} & " + " & ".join(f"{x:.2f}" for x in c) + " \\\\")
        mac[f"{s}utilarr"] = f"{c[0]:.2f}"
        mac[f"{s}rhosvc"] = f"{c[1]:.2f}"
        mac[f"{s}utilall"] = f"{c[2]:.2f}"
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_util.tex", lines)
    ks = sorted((k for k in g if k[0] == "load"), key=lambda k: float(k[1]))
    xs = [float(k[1]) for k in ks]
    fig, ax = plt.subplots(figsize=(3.4, 2.6))
    ax.plot([min(xs), max(xs)], [min(xs), max(xs)], ":", color="0.4", lw=0.8, label="nominal")
    for s in MAIN:
        ys = [col(g, k, s, "util_up_arr").mean() for k in ks]
        ax.plot(xs, ys, "-o", ms=3, lw=1, color=col_map[s], label=s)
    ax.set_xlabel("nominal offered load")
    ax.set_ylabel("realized utilization (busy / up time)")
    ax.legend(fontsize=6, ncol=2, frameon=False)
    fig.tight_layout()
    savefig(fig, figdir, "fig_utilization")
    for i, k in enumerate(ks):
        for s in MAIN:
            mac[f"{s}load{'ABCDE'[i]}util"] = f"{col(g, k, s, 'util_up_arr').mean():.2f}"


def billing_window(g, gen, mac):
    ms = (("cost_per_job", "z"), ("cost_job_idle50", "mh"), ("cost_job_idle100", "mf"),
          ("cost_job_win50", "wh"), ("cost_job_win100", "wf"))
    lines = ["\\begin{tabular}{lrrrrr}", "\\toprule",
             "Change from FIFO (\\%) & Busy only & \\multicolumn{2}{c}{Idle over makespan} & \\multicolumn{2}{c}{Idle over arrival window} \\\\",
             "\\cmidrule(lr){3-4}\\cmidrule(lr){5-6}", " & & 50\\% & 100\\% & 50\\% & 100\\% \\\\", "\\midrule"]
    for s in ALL[1:]:
        cis = [rel_ci(g, BASE, s, m) for m, _ in ms]
        lines.append(f"{s} & " + " & ".join(f"{c[0]:+.1f}" for c in cis) + " \\\\")
        for (m, t), c in zip(ms, cis):
            put(mac, f"{s}bw{t}", c, "+.1f")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_billwin.tex", lines)
    h = col(g, BASE, "FIFO", "horizon").mean() / 3600
    mac["horizonh"] = f"{h:.0f}"
    for s in ("FIFO", "COST"):
        mac[f"{s}makespanh"] = f"{col(g, BASE, s, 'makespan').mean() / 3600:.1f}"


def tails(g, gen, mac):
    lines = ["\\begin{tabular}{lrrr}", "\\toprule",
             "Scheduler & $\\Delta$P95 (min) & $\\Delta$P99 (min) & $\\Delta$max (min) \\\\", "\\midrule"]
    for s in ALL[1:]:
        cis = [diff_ci(g, BASE, s, m, 1 / 60) for m in ("p95_wait", "p99_wait", "max_wait")]
        lines.append(f"{s} & " + " & ".join(fmt(c, "+.0f") for c in cis) + " \\\\")
        for nm, c in zip(("pnf", "pnn", "max"), cis):
            put(mac, f"{s}dt{nm}", c, "+.0f")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_tailpaired.tex", lines)
    for s in ALL:
        mac[f"{s}maxratio"] = f"{col(g, BASE, s, 'max_wait').mean() / col(g, BASE, 'FIFO', 'max_wait').mean():.2f}"
    names = {s: col(g, BASE, s, "p99_wait").mean() for s in ALL}
    mac["longestpnn"] = max(names, key=names.get)
    names = {s: col(g, BASE, s, "max_wait").mean() for s in ALL}
    mac["longestmax"] = max(names, key=names.get)
    mac["shortestmax"] = min(names, key=names.get)


def policy_fairness(g, gen, mac):
    lines = ["\\begin{tabular}{lrrr}", "\\toprule",
             "Scheduler & Under-share users (min) & Over-share users (min) & Ratio \\\\", "\\midrule"]
    for s in MAIN:
        u, o = col(g, BASE, s, "under_wait").mean() / 60, col(g, BASE, s, "over_wait").mean() / 60
        r = col(g, BASE, s, "over_wait") / np.maximum(col(g, BASE, s, "under_wait"), 1.0)
        lines.append(f"{s} & {u:.1f} & {o:.1f} & {r.mean():.1f} \\\\")
        mac[f"{s}underwait"], mac[f"{s}overwait"], mac[f"{s}isoratio"] = f"{u:.1f}", f"{o:.1f}", f"{r.mean():.1f}"
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_policyfair.tex", lines)
    for s in ("SJF", "FAIR"):
        put(mac, f"{s}dunder", diff_ci(g, BASE, s, "under_wait", 1 / 60), "+.1f")
        put(mac, f"{s}dover", diff_ci(g, BASE, s, "over_wait", 1 / 60), "+.1f")
    # the same metric under three user mixes
    lines = ["\\begin{tabular}{llrrr}", "\\toprule", "Mix & Sched. & Under-share (min) & Over-share (min) & Light users (min) \\\\", "\\midrule"]
    for v in ("balanced", "base", "extreme"):
        for s in ("FIFO", "SJF", "FAIR"):
            k = ("skew", v)
            c = [col(g, k, s, m).mean() / 60 for m in ("under_wait", "over_wait", "light_wait")]
            lines.append(f"{v} & {s} & " + " & ".join(f"{x:.1f}" for x in c) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_skew.tex", lines)


def fleet_scale(g, gen, mac, plt, savefig, figdir, col_map):
    keys = [BASE] + [k for k in sorted((k for k in g if k[0] == "fleet_scale"), key=lambda k: int(k[1]))]
    if len(keys) < 2:
        return
    ns = [12] + [12 * int(k[1]) for k in keys[1:]]
    nseeds = {k: len(g[k]["FIFO"]) for k in keys}
    lines = ["\\begin{tabular}{l" + "rr" * len(keys) + "}", "\\toprule",
             "Workers & " + " & ".join(f"\\multicolumn{{2}}{{c}}{{{n}}}" for n in ns) + " \\\\",
             "Scheduler & " + " & ".join("Dl. & Wait" for _ in keys) + " \\\\", "\\midrule"]
    for s in MAIN:
        cells = []
        for k in keys:
            cells += [f"{col(g, k, s, 'deadline_ok').mean():.2f}", f"{col(g, k, s, 'mean_wait').mean() / 60:.0f}"]
        lines.append(f"{s} & " + " & ".join(cells) + " \\\\")
    lines += ["\\midrule", "\\multicolumn{" + str(1 + 2 * len(keys)) + "}{l}{Paired change from FIFO} \\\\"]
    for s in ("SJF", "DEADLINE", "COST", "FAIR"):
        cells = []
        for i, k in enumerate(keys):
            cs = rel_ci_k(g, k, s, "cost_per_job")
            dl = paired_diff_ci(col(g, k, s, "deadline_ok"), col(g, k, "FIFO", "deadline_ok"), seed=3)
            cells += [f"{cs[0]:+.1f}\\%", f"{dl[0] * 100:+.1f} pp"]
            put(mac, f"{s}fs{'ABC'[i]}cost", cs, "+.1f")
            put(mac, f"{s}fs{'ABC'[i]}dl", tuple(v * 100 for v in dl), "+.1f")
        lines.append(f"{s} & " + " & ".join(cells) + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_fleet.tex", lines)
    for i, k in enumerate(keys):
        for s in MAIN:
            for m, nm, f in (("deadline_ok", "dl", "{:.3f}"), ("util_up_arr", "util", "{:.2f}"), ("p99_wait", "pnn", None),
                             ("mean_wait", "wait", None)):
                v = col(g, k, s, m).mean()
                mac[f"{s}fs{'ABC'[i]}m{nm}"] = f.format(v) if f else f"{v / 60:.0f}"
    mac["FSseeds"] = str(nseeds[keys[-1]])
    mac["FSmax"] = str(ns[-1])
    fig, axs = plt.subplots(1, 2, figsize=(5.2, 2.2))
    for s in MAIN:
        axs[0].plot(ns, [col(g, k, s, "deadline_ok").mean() for k in keys], "-o", ms=3, lw=1, color=col_map[s], label=s)
        axs[1].plot(ns, [col(g, k, s, "mean_wait").mean() / 60 for k in keys], "-o", ms=3, lw=1, color=col_map[s])
    for ax, yl in zip(axs, ("deadline success", "mean wait (min)")):
        ax.set_xscale("log", base=2)
        ax.set_xticks(ns)
        ax.set_xticklabels(ns)
        ax.set_xlabel("workers")
        ax.set_ylabel(yl)
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=5, fontsize=6.5, frameon=False)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    savefig(fig, figdir, "fig_fleet")


def rel_ci_k(g, key, sched, m, seed=3):
    x, y = col(g, key, sched, m), col(g, key, "FIFO", m)
    return boot_ci(100 * (x - y) / y, seed=seed)


def sanity(raw, gen, mac):
    import csv
    p = raw / "sanity_summary.csv"
    if not p.exists():
        return
    rows = list(csv.DictReader(open(p)))
    lines = ["\\begin{tabular}{lrrrrr}", "\\toprule",
             "Case & $\\rho$ & Simulated (s) & Analytic (s) & Ratio & 95\\% interval \\\\", "\\midrule"]
    tags = {"M/G/1 FIFO": "Fifo", "M/G/1 SJF": "Sjf", "M/G/4 FIFO": "Four"}
    seen = {}
    for r in rows:
        lab = r["case"] if r["c"] == "1" else r["case"].replace("M/G/4", "M/G/4 (approx.)")
        lines.append(f"{lab} & {float(r['rho']):.1f} & {float(r['sim_wait_s']):.0f} & {float(r['theory_wait_s']):.0f} & "
                     f"{float(r['ratio']):.3f} & [{float(r['ratio_lo']):.3f}, {float(r['ratio_hi']):.3f}] \\\\")
        i = seen.get(r["case"], 0)
        seen[r["case"]] = i + 1
        k = f"San{tags[r['case']]}{'AB'[i]}"
        mac[k] = f"{float(r['ratio']):.2f}"
        mac[k + "lo"] = f"{float(r['ratio_lo']):.2f}"
        mac[k + "hi"] = f"{float(r['ratio_hi']):.2f}"
    mac["SanSeeds"] = rows[0]["n_seeds"]
    lines += ["\\bottomrule", "\\end{tabular}"]
    write(gen, "table_sanity.tex", lines)
