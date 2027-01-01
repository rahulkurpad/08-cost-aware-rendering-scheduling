import numpy as np

from .data import load_hosts, load_scenes
from .rdb import lease_cost_seconds
from .sim import Sim

_CACHE = {}
CLASSES = ("CPU", "OPENCL", "CUDA", "OPTIX")


def _data():
    if "d" not in _CACHE:
        _CACHE["d"] = (load_hosts(), load_scenes())
    return _CACHE["d"]


def jain(x):
    x = np.asarray(x, float)
    return float(x.sum() ** 2 / (len(x) * (x ** 2).sum())) if len(x) and (x ** 2).sum() > 0 else 1.0


def overlap(spans, a, b):
    return sum(max(0.0, min(e, b) - max(s, a)) for s, e in spans)


def summarize(sim):
    """Per-run metrics. Waits, slowdowns and utilization are over completed jobs; deadline success
    counts a rejected job as a miss; cost per job divides by all submitted jobs."""
    cfg = sim.cfg
    JA = sim.jobs
    J = [j for j in JA if not j.rejected]
    arr = np.array([j.arrival for j in J])
    fin = np.array([j.finish for j in J])
    svc = np.array([j.final_service for j in J])
    first = np.array([j.first_start for j in J])
    dl = np.array([j.deadline for j in J])
    user = np.array([j.user for j in J])
    wait = fin - arr - svc
    bsd = (fin - arr) / np.maximum(svc, cfg.bsd_tau_s)
    cost = sum(w.cost for w in sim.workers)
    wasted = sum(w.wasted_cost for w in sim.workers)
    users = sorted(set(user.tolist()))
    ubsd = [float(bsd[user == u].mean()) for u in users]
    heavy = user == 0
    work = np.array([j.work for j in J])
    work_all = np.array([j.work for j in JA])
    large = work >= np.quantile(work_all, 0.8)
    makespan = float(fin.max())
    n = len(JA)
    busy = sum(w.busy_time for w in sim.workers)
    idle_cost = sum(w.price_s * max(makespan - w.busy_time, 0.0) for w in sim.workers)
    horizon = float(max(j.arrival for j in JA))
    busy_h = [overlap(w.spans, 0.0, horizon) for w in sim.workers]
    up_h = [horizon - overlap(w.downs, 0.0, horizon) for w in sim.workers]
    up_all = [makespan - overlap(w.downs, 0.0, makespan) for w in sim.workers]
    idle_win = sum(w.price_s * max(horizon - b, 0.0) for w, b in zip(sim.workers, busy_h))
    user_all = np.array([j.user for j in JA])
    users_all = sorted(set(user_all.tolist()))
    dem = {u: float(work_all[user_all == u].sum()) for u in users_all}
    entitled = work_all.sum() / len(users_all)
    under = np.array([dem[u] < entitled for u in user])
    w_under = float(wait[under].mean()) if under.any() else float(wait.mean())
    w_over = float(wait[~under].mean()) if (~under).any() else float(wait.mean())
    by_cls = {}
    for w in sim.workers:
        by_cls[w.cls] = by_cls.get(w.cls, 0.0) + w.cost
    out = dict(
        cost=cost, cost_per_job=cost / len(JA), wasted_frac=wasted / cost if cost else 0.0,
        mean_wait=float(wait.mean()), p95_wait=float(np.percentile(wait, 95)), max_wait=float(wait.max()),
        mean_first_wait=float((first - arr).mean()),
        mean_bsd=float(bsd.mean()), deadline_ok=float((fin <= dl).sum() / len(JA)),
        starved=float((wait > cfg.starve_s).mean()),
        starved_1h=float((wait > 3600).mean()), starved_4h=float((wait > 14400).mean()),
        jain_bsd=jain(ubsd), light_bsd=float(bsd[~heavy].mean()), heavy_bsd=float(bsd[heavy].mean()),
        p99_wait=float(np.percentile(wait, 99)), light_wait=float(wait[~heavy].mean()),
        heavy_wait=float(wait[heavy].mean()), large_wait=float(wait[large].mean()),
        large_starved=float((wait[large] > cfg.starve_s).mean()),
        makespan=makespan,
        util=float(sum(w.busy_time for w in sim.workers) / (len(sim.workers) * makespan)),
        failures=sim.failures, retries=int(sum(j.attempts - 1 for j in J)),
        seat_util=float(sim.seat_time / (max(cfg.license_seats, 1) * makespan)),
        cost_job_idle50=(cost + 0.5 * idle_cost) / n, cost_job_idle100=(cost + idle_cost) / n,
        util_up_arr=float(sum(busy_h) / sum(up_h)), rho_svc=float(svc.sum() / sum(up_h)),
        util_up_all=float(busy / sum(up_all)), horizon=horizon,
        cost_job_win50=(cost + 0.5 * idle_win) / n, cost_job_win100=(cost + idle_win) / n,
        under_wait=w_under, over_wait=w_over, iso_ratio=w_over / max(w_under, 1.0),
        wasted_job=wasted / n, busy_per_job=busy / n, price_per_busy_s=cost / busy,
    )
    for c in CLASSES:
        out[f"costjob_{c}"] = by_cls.get(c, 0.0) / n
    pbar = sum(w.price_s for w in sim.workers) / sum(1.0 / w.rel for w in sim.workers)
    out["spend_ratio"] = cost / (pbar * sum(j.est_work for j in J))
    for W in (900.0, 3600.0, 14400.0):
        out[f"cost_job_lease{int(W)}"] = sum(w.price_s * lease_cost_seconds(w.spans, W) for w in sim.workers) / n
    nd = len(J)
    out["reject_frac"] = 1.0 - nd / len(JA)
    out["rejected_end_frac"] = sim.rejected_end / len(JA)
    out["deferred_frac"] = float(np.mean([bool(j.deferred) for j in JA]))
    out["deadline_ok_admitted"] = float((fin <= dl).mean())
    out["cost_per_done"] = cost / nd
    out["throughput_jph"] = nd / (makespan / 3600.0)
    out["work_per_h"] = float(work.sum()) / (makespan / 3600.0)
    out["starved_8h"] = float((wait > 28800).mean())
    if sim.budget_on:
        out["cap_ratio"] = cost / sim.cap
        out["cap_over_max"] = sim.max_over
        out["budget_gamma"] = sim.gamma()
        out["dl_infeasible_frac"] = float(np.mean([bool(j.dl_infeasible) for j in JA]))
        out["bud_infeasible_frac"] = float(np.mean([bool(j.bud_infeasible) for j in JA]))
    else:
        for k in ("cap_ratio", "cap_over_max", "budget_gamma", "dl_infeasible_frac", "bud_infeasible_frac"):
            out[k] = float("nan")
    lease_s = sum(lease_cost_seconds(w.spans, cfg.lease_s) for w in sim.workers)
    out["cost_job_lease"] = sum(w.price_s * lease_cost_seconds(w.spans, cfg.lease_s) for w in sim.workers) / n
    out["lease_busy_frac"] = busy / lease_s if lease_s else 1.0
    dl_slack = dl - arr
    late = np.maximum(fin - dl, 0.0)
    out["mean_late"] = float(late.mean())
    out["p95_late"] = float(np.percentile(late, 95))
    out["dl_light"] = float((fin[~heavy] <= dl[~heavy]).mean())
    out["dl_heavy"] = float((fin[heavy] <= dl[heavy]).mean())
    out["dl_large"] = float((fin[large] <= dl[large]).mean())
    out["mean_slack_h"] = float(dl_slack.mean() / 3600)
    lam = getattr(sim.sched, "lam", None)
    out["rdb_lambda_end"] = float(lam) if lam is not None else float("nan")
    return out


def run_one(seed, cfg, sched):
    hosts, scenes = _data()
    return summarize(Sim(seed, cfg, sched, hosts, scenes).run())
