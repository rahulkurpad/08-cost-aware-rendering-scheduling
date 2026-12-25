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
    cfg = sim.cfg
    J = sim.jobs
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
    large = work >= np.quantile(work, 0.8)
    makespan = float(fin.max())
    n = len(J)
    busy = sum(w.busy_time for w in sim.workers)
    idle_cost = sum(w.price_s * max(makespan - w.busy_time, 0.0) for w in sim.workers)
    horizon = float(arr.max())
    busy_h = [overlap(w.spans, 0.0, horizon) for w in sim.workers]
    up_h = [horizon - overlap(w.downs, 0.0, horizon) for w in sim.workers]
    up_all = [makespan - overlap(w.downs, 0.0, makespan) for w in sim.workers]
    idle_win = sum(w.price_s * max(horizon - b, 0.0) for w, b in zip(sim.workers, busy_h))
    users_all = sorted(set(user.tolist()))
    dem = {u: float(work[user == u].sum()) for u in users_all}
    entitled = work.sum() / len(users_all)
    under = np.array([dem[u] < entitled for u in user])
    w_under = float(wait[under].mean()) if under.any() else float(wait.mean())
    w_over = float(wait[~under].mean()) if (~under).any() else float(wait.mean())
    by_cls = {}
    for w in sim.workers:
        by_cls[w.cls] = by_cls.get(w.cls, 0.0) + w.cost
    out = dict(
        cost=cost, cost_per_job=cost / len(J), wasted_frac=wasted / cost if cost else 0.0,
        mean_wait=float(wait.mean()), p95_wait=float(np.percentile(wait, 95)), max_wait=float(wait.max()),
        mean_first_wait=float((first - arr).mean()),
        mean_bsd=float(bsd.mean()), deadline_ok=float((fin <= dl).mean()),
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
