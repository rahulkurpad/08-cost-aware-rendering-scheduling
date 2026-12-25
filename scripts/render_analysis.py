"""Analysis of the measured renders in results/real_renders/renders.csv.

Checks three assumptions of the simulator's timing model, job time = W_scene * r_worker * exp(eps):
  proportionality  time grows in proportion to the work multiplier (samples), with no fixed part;
  separability     log time = scene term + machine term, so one relative speed per machine works for every scene;
  independence     workers do not slow each other down (co-run block).
Also reports repeat noise, CPU thread scaling and the host load during the run.
"""
import csv
import itertools
import json

import numpy as np

SET_ORDER = ["CPU2", "CPU4", "CPU8", "METAL"]
SET_LABEL = {"CPU2": "CPU, 2 threads", "CPU4": "CPU, 4 threads", "CPU8": "CPU, 8 threads", "METAL": "Metal GPU"}
OPEN_DATA_REF = {"bmw27": 130.585, "classroom": 345.483}
FILE_SAMPLES = {"bmw27": 1225, "classroom": 300}
# The scene files render at 50% (bmw27) and 100% (classroom) of 1920x1080; the measured runs use 50% for both.
FILE_PIXEL_FACTOR = {"bmw27": 1.0, "classroom": 4.0}


def load(path):
    rows = list(csv.DictReader(open(path)))
    for r in rows:
        for k in ("threads", "samples", "repeat", "order"):
            r[k] = int(r[k])
        for k in ("render_s", "process_s", "load1_before", "load1_after"):
            r[k] = float(r[k])
        r["setting"] = "METAL" if r["device"] == "METAL" else f"CPU{r['threads']}"
    return rows


def fit_additive(cells):
    """Least squares for log t = a_scene + b_setting (b_CPU8 = 0). cells: {(scene, setting): log t}."""
    scenes = sorted({s for s, _ in cells})
    sets = [x for x in SET_ORDER if any(k[1] == x for k in cells)]
    cols = [("s", s) for s in scenes] + [("m", m) for m in sets if m != "CPU8"]
    keys = sorted(cells)
    X = np.zeros((len(keys), len(cols)))
    for i, (s, m) in enumerate(keys):
        X[i, cols.index(("s", s))] = 1
        if m != "CPU8":
            X[i, cols.index(("m", m))] = 1
    y = np.array([cells[k] for k in keys])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return keys, X @ beta, y, dict(zip(cols, beta))


def run(path, gen, mac, raw, plt=None, savefig=None, figdir=None):
    rows = load(path)
    env = json.load(open(path.parent / "env.json"))
    solo = [r for r in rows if r["block"] == "solo"]
    cell = {}
    for r in solo:
        cell.setdefault((r["scene"], r["setting"], r["samples"]), []).append(r["render_s"])
    stats = {k: (float(np.mean(v)), float(np.std(np.log(v), ddof=1)), len(v)) for k, v in cell.items()}
    rep_sd = [v[1] for v in stats.values()]
    out = dict(n_solo=len(solo), n_corun=len(rows) - len(solo), repeat_logsd_median=float(np.median(rep_sd)),
               repeat_logsd_max=float(np.max(rep_sd)))

    # proportionality: two sample levels per scene and setting
    prop = []
    for sc, st in itertools.product(sorted({k[0] for k in cell}), SET_ORDER):
        ss = sorted(k[2] for k in cell if k[0] == sc and k[1] == st)
        if len(ss) != 2:
            continue
        lo, hi = stats[(sc, st, ss[0])][0], stats[(sc, st, ss[1])][0]
        b = (hi - lo) / (ss[1] - ss[0])
        a = lo - b * ss[0]
        prop.append(dict(scene=sc, setting=st, s_lo=ss[0], s_hi=ss[1], t_lo=lo, t_hi=hi, ratio=hi / lo,
                         ideal=ss[1] / ss[0], fixed_s=a, fixed_frac_lo=a / lo, fixed_frac_hi=a / hi, per_sample=b))
    out["proportionality"] = prop

    # separability on the per-sample slope (the part that scales with job size) and on raw large-size times
    sep = {}
    for name, val in (("slope", {(p["scene"], p["setting"]): np.log(p["per_sample"]) for p in prop}),
                      ("large", {(p["scene"], p["setting"]): np.log(p["t_hi"]) for p in prop})):
        keys, pred, y, beta = fit_additive(val)
        res = y - pred
        loo = []
        for i, k in enumerate(keys):
            sub = {kk: vv for kk, vv in val.items() if kk != k}
            kk2, _, _, b2 = fit_additive(sub)
            pk = b2[("s", k[0])] + (b2.get(("m", k[1]), 0.0) if k[1] != "CPU8" else 0.0)
            loo.append(float(np.exp(val[k] - pk) - 1))
        sep[name] = dict(resid_sd=float(np.sqrt((res ** 2).sum() / max(len(y) - len(beta), 1))),
                         max_abs_resid=float(np.max(np.abs(res))), loo_err=loo,
                         loo_max=float(np.max(np.abs(loo))), keys=[list(k) for k in keys],
                         rel={m: float(np.exp(beta.get(("m", m), 0.0))) for m in SET_ORDER})
    out["separability"] = sep

    # relative speed of each setting per scene (large size), CPU8 = 1
    relsc = {}
    for sc in sorted({k[0] for k in cell}):
        hi = max(k[2] for k in cell if k[0] == sc)
        base = stats[(sc, "CPU8", hi)][0]
        relsc[sc] = {st: stats[(sc, st, hi)][0] / base for st in SET_ORDER}
    out["rel_by_scene"] = relsc

    # co-run interference
    co = [r for r in rows if r["block"] == "corun"]
    if co:
        s_hi = co[0]["samples"]
        for dev, st in (("METAL", "METAL"), ("CPU", "CPU8")):
            t = [r["render_s"] for r in co if r["device"] == dev]
            solo_t = stats[("bmw27", st, s_hi)][0]
            out[f"corun_{st}"] = dict(mean=float(np.mean(t)), solo=solo_t, slowdown=float(np.mean(t) / solo_t),
                                      n=len(t), min=float(np.min(t)), max=float(np.max(t)))

    # scene weight against Open Data, extrapolating the per-sample cost to the file's own sample count
    ps = {(p["scene"], p["setting"]): p["per_sample"] for p in prop}
    sw = {}
    for st in SET_ORDER:
        if ("bmw27", st) in ps and ("classroom", st) in ps:
            sw[st] = (ps[("classroom", st)] * FILE_SAMPLES["classroom"] * FILE_PIXEL_FACTOR["classroom"]) / (
                ps[("bmw27", st)] * FILE_SAMPLES["bmw27"] * FILE_PIXEL_FACTOR["bmw27"])
    out["scene_ratio_measured"] = sw
    out["scene_ratio_opendata"] = OPEN_DATA_REF["classroom"] / OPEN_DATA_REF["bmw27"]
    loads = [r["load1_before"] for r in rows] + [r["load1_after"] for r in rows]
    out["load1_median"] = float(np.median(loads))
    out["load1_min"] = float(np.min(loads))
    out["load1_max"] = float(np.max(loads))
    # does host load explain repeat variation? correlation of within-cell log residual with load
    res, ld = [], []
    for r in solo:
        k = (r["scene"], r["setting"], r["samples"])
        res.append(np.log(r["render_s"]) - np.mean(np.log(cell[k])))
        ld.append((r["load1_before"] + r["load1_after"]) / 2)
    out["load_resid_corr"] = float(np.corrcoef(res, ld)[0, 1])
    json.dump(out, open(raw / "render_summary.json", "w"), indent=1)

    # --- table and macros -----------------------------------------------------------------
    lines = ["\\begin{tabular}{llrrrrr}", "\\toprule",
             "Scene & Setting & $t(S)$ (s) & $t(4S)$ (s) & Ratio & Fixed part (s) & Repeat sd \\\\", "\\midrule"]
    for p in prop:
        sd = max(stats[(p["scene"], p["setting"], p["s_lo"])][1], stats[(p["scene"], p["setting"], p["s_hi"])][1])
        lines.append(f"\\texttt{{{p['scene']}}} & {SET_LABEL[p['setting']]} & {p['t_lo']:.1f} & {p['t_hi']:.1f} & "
                     f"{p['ratio']:.2f} & {p['fixed_s']:.1f} & {sd:.3f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    (gen / "table_renders.tex").write_text("\n".join(lines) + "\n")

    lines = ["\\begin{tabular}{lrrrr}", "\\toprule",
             "Setting & \\texttt{bmw27} & \\texttt{classroom} & Additive fit & LOO error (\\%) \\\\", "\\midrule"]
    keys = [tuple(k) for k in sep["slope"]["keys"]]
    for st in SET_ORDER:
        errs = [abs(e) for k, e in zip(keys, sep["slope"]["loo_err"]) if k[1] == st]
        lines.append(f"{SET_LABEL[st]} & {relsc['bmw27'][st]:.2f} & {relsc['classroom'][st]:.2f} & "
                     f"{sep['slope']['rel'][st]:.2f} & {100 * max(errs):.0f} \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    (gen / "table_renders_sep.tex").write_text("\n".join(lines) + "\n")

    mac["RRnsolo"] = str(out["n_solo"])
    mac["RRncorun"] = str(out["n_corun"])
    mac["RRrepsdmed"] = f"{out['repeat_logsd_median']:.3f}"
    mac["RRrepsdmax"] = f"{out['repeat_logsd_max']:.3f}"
    mac["RRfixmin"] = f"{min(p['fixed_s'] for p in prop):.1f}"
    mac["RRfixmax"] = f"{max(p['fixed_s'] for p in prop):.1f}"
    mac["RRfixfracmax"] = f"{100 * max(p['fixed_frac_lo'] for p in prop):.0f}"
    mac["RRfixfracmin"] = f"{100 * min(p['fixed_frac_lo'] for p in prop):.0f}"
    mac["RRfixfrachimax"] = f"{100 * max(p['fixed_frac_hi'] for p in prop):.0f}"
    mac["RRratiomin"] = f"{min(p['ratio'] for p in prop):.2f}"
    mac["RRratiomax"] = f"{max(p['ratio'] for p in prop):.2f}"
    for nm in ("slope", "large"):
        mac[f"RRsep{nm}sd"] = f"{sep[nm]['resid_sd']:.3f}"
        mac[f"RRsep{nm}loo"] = f"{100 * sep[nm]['loo_max']:.0f}"
    for sc in relsc:
        mac[f"RRmetal{sc}"] = f"{relsc[sc]['METAL']:.2f}"
        mac[f"RRcputwo{sc}"] = f"{relsc[sc]['CPU2']:.2f}"
        mac[f"RRcpufour{sc}"] = f"{relsc[sc]['CPU4']:.2f}"
    for st in ("METAL", "CPU8"):
        if f"corun_{st}" in out:
            mac[f"RRco{st.lower().replace('8', 'eight')}"] = f"{out[f'corun_{st}']['slowdown']:.2f}"
    for st, v in sw.items():
        mac[f"RRscene{st.lower().replace('2', 'two').replace('4', 'four').replace('8', 'eight')}"] = f"{v:.2f}"
    mac["RRsceneod"] = f"{out['scene_ratio_opendata']:.2f}"
    mac["RRloadmed"] = f"{out['load1_median']:.0f}"
    mac["RRloadmin"] = f"{out['load1_min']:.0f}"
    mac["RRloadmax"] = f"{out['load1_max']:.0f}"
    mac["RRloadcorr"] = f"{out['load_resid_corr']:+.2f}"
    mac["RRminutes"] = f"{env['minutes']:.0f}"
    mac["RRblender"] = env["blender_version"].split(" ")[0]

    if plt is not None:
        fig, axs = plt.subplots(1, 2, figsize=(7.0, 2.3))
        mk = {"bmw27": "o", "classroom": "s"}
        cc = {"CPU2": "#999999", "CPU4": "#555555", "CPU8": "#000000", "METAL": "#D55E00"}
        for p in prop:
            for s in (p["s_lo"], p["s_hi"]):
                xs = cell[(p["scene"], p["setting"], s)]
                axs[0].plot([s] * len(xs), xs, mk[p["scene"]], color=cc[p["setting"]], ms=3, mfc="none")
            xx = np.array([0, p["s_hi"]])
            axs[0].plot(xx, p["fixed_s"] + p["per_sample"] * xx, "-", color=cc[p["setting"]], lw=0.8)
        axs[0].set_xlabel("samples per pixel")
        axs[0].set_ylabel("render time (s)")
        axs[0].set_title("Time against job size, with line through the two means")
        for st, c in cc.items():
            axs[0].plot([], [], "-", color=c, label=SET_LABEL[st])
        for sc, m in mk.items():
            axs[0].plot([], [], m, color="k", mfc="none", label=sc)
        axs[0].legend(fontsize=5.5, ncol=2)
        keys = [tuple(k) for k in sep["slope"]["keys"]]
        val = {(p["scene"], p["setting"]): p["per_sample"] for p in prop}
        for k, e in zip(keys, sep["slope"]["loo_err"]):
            obs = val[k]
            axs[1].plot(obs / (1 + e), obs, mk[k[0]], color=cc[k[1]], ms=4)
        lim = [min(val.values()) * 0.7, max(val.values()) * 1.4]
        axs[1].plot(lim, lim, ":", color="k", lw=0.7)
        axs[1].set_xscale("log")
        axs[1].set_yscale("log")
        axs[1].set_xlabel("predicted s/sample (leave one out)")
        axs[1].set_ylabel("measured s/sample")
        axs[1].set_title("Scene x machine separability")
        fig.tight_layout()
        savefig(fig, figdir, "fig_renders")
    return out
