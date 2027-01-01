"""RDB: reservation-based deadline-and-budget dispatch.

At every scheduling event RDB rebuilds a short plan:

1. Order. Queued jobs in earliest-deadline order; jobs that cannot meet their deadline on the
   fastest up worker go last (same order as EDF). Only the first K = k_factor * |up workers|
   startable jobs are planned.
2. Reservations. Each up worker w has an expected free time a_w: now for an idle worker, the
   expected end of the running attempt for a busy one. Planning a job on w advances a_w by the
   job's estimated runtime, so later jobs in the plan see the queue that earlier deferrals built.
3. Risk-priced choice. For job j and worker w, with start s = a_w and estimated runtime
   r = est_work * rel_w, the miss probability is P = 1 - Phi((ln(d - now) - ln(s - now + r)) / sigma),
   sigma being an online estimate of the log error of runtime estimates. The score is
   m_w(j) + lambda * P, where m_w(j) is the marginal billed cost under the configured billing model:
     busy:      price_w * r
     window:    price_w * (seconds of new lease windows of length W that the attempt adds)
     always_on: 0 (the fleet is paid for anyway)
   The job goes to the worker with the lowest score (ties: earlier finish, lower index). If that
   worker is idle and not already promised to an earlier job in the plan, the job starts now;
   otherwise the job holds the reservation and waits. A job whose lowest miss probability exceeds
   lost_p is a lost cause: it takes the cheapest idle worker if one is free and never reserves.
   Ties go to the earlier start, then the earlier finish, then the lower index, so with zero
   marginal cost the rule waits only when waiting lowers the miss probability.
4. Budget controller. lambda is the price of a deadline miss in cost units. The operator states a
   budget ratio b: spend at most b * pbar per second of estimated reference work, where
   pbar = sum_w price_w / sum_w (1 / rel_w) is the price of reference work when every worker is
   equally busy. After each completion, with R the estimated reference work completed so far and
   C the busy-time cost billed so far, B = b * pbar * R and
   lambda <- clip(lambda * exp(kappa * (B - C) / B), lam_min, lam_max).
   Spending under budget raises lambda (buy deadline safety); spending over budget lowers it.
   kappa = 0 gives a fixed lambda. Under always_on billing the controller is off, because the
   bill does not depend on the schedule.

The ablation switches (reserve, risk, order, sigma_online) remove one component each.

Starvation guard (RDB-SG; parameters cfg.rdb_age_s = A and cfg.rdb_guard_s = G, fixed by the
preregistered tuning in scripts/tune_v3.py):
5. Maximum-wait target. With f_j = a_j + A + (runtime on the fastest up worker), every job is
   planned against min(d_j, f_j) while d_j is reachable and against f_j once it is not; that
   planning deadline sets both its place in the EDF order and its miss probability. A job with a
   loose deadline therefore cannot be deferred past its wait target to save cost, and a late job is
   not put last. (A first version used f_j only for late jobs; on the tuning seeds it raised the
   99th-percentile wait, see results/v3/superseded/.)
6. Hard guard. A job that has waited G seconds is protected: protected jobs are planned first,
   oldest first, outside the K limit; each takes the worker with the earliest estimated finish,
   ignoring cost and lambda, and reserves it if it is busy. G = inf turns the guard off.

Calibration-aware planning (cal=True, RDB-SG-Cal): estimated runtimes add the calibrated fixed
overhead and the same-host slowdown when the partner worker is busy or promised in the plan.

Hard budget (cfg.budget_beta > 0, see sim.py): placements that would break the budget reserve are
skipped; a job with no affordable placement waits.

MATCH is a per-event assignment optimizer over the same score: at every event the first K jobs in
EDF order are matched by a minimum-cost bipartite assignment (Hungarian method) to slots, one per
idle worker (start now) and one per busy worker (start at the estimated end of its attempt), with a
defer slot per job priced above any real slot. Jobs matched to idle workers start; the others wait
for the next event. Lost causes may not take a busy-worker slot. It solves the one-slot-deep plan
exactly where RDB fills a deeper plan greedily; it is a baseline, not a full-horizon optimizer.
"""
import math

import numpy as np


def lease_extra(w, s, e, W, state):
    """Extra billed seconds on worker w if an attempt runs over [s, e], under lease windows of length W.
    state = (lease_start, paid_end) of the worker's open lease, or None."""
    if state is None or s >= state[1]:
        return math.ceil((e - s) / W) * W
    ls, pe = state
    if e <= pe:
        return 0.0
    return math.ceil((e - ls) / W) * W - (pe - ls)


def lease_cost_seconds(spans, W):
    """Billed seconds for busy spans under lease windows of length W: a lease opens at the start of
    the first span after the previous lease ended, is paid in whole windows from its own start, and
    is extended by whole windows while spans start before its paid end."""
    total, state = 0.0, None
    for s, e in sorted(spans):
        if state is None or s >= state[1]:
            if state is not None:
                total += state[1] - state[0]
            state = (s, s + math.ceil((e - s) / W) * W)
        elif e > state[1]:
            state = (state[0], state[0] + math.ceil((e - state[0]) / W) * W)
    if state is not None:
        total += state[1] - state[0]
    return total


class RDB:
    def __init__(self, billing="busy", reserve=True, risk=True, order="EDF", sigma_online=True,
                 controller=True, guard=False, cal=False, name="RDB"):
        self.billing, self.reserve, self.risk = billing, reserve, risk
        self.guard, self.cal = guard, cal
        self.order_name, self.sigma_online, self.controller = order, sigma_online, controller
        self.name = name
        self.lam = None
        self.n_done = 0
        self.ss, self.ns = 0.0, 0
        self.lease = {}
        self.ref = 0.0
        self.pbar = None
        self.lam_trace = []

    # --- state ---------------------------------------------------------------------------
    def _init(self, cfg):
        if self.lam is None:
            self.lam = cfg.rdb_lambda0

    def sigma(self, cfg):
        if not self.sigma_online:
            return cfg.rdb_sigma0
        n0 = 20.0
        return math.sqrt((n0 * cfg.rdb_sigma0 ** 2 + self.ss) / (n0 + self.ns))

    def _lease_state(self, w, W):
        """Open lease of w from its finished spans (cached incrementally)."""
        k, st = self.lease.get(w.idx, (0, None))
        for s, e in w.spans[k:]:
            if st is None or s >= st[1]:
                st = (s, s + math.ceil((e - s) / W) * W)
            elif e > st[1]:
                st = (st[0], st[0] + math.ceil((e - st[0]) / W) * W)
        self.lease[w.idx] = (len(w.spans), st)
        if w.job is not None:
            s = w.start
            e = s + w.job.est_work * w.rel
            if st is None or s >= st[1]:
                st = (s, s + math.ceil(max(e - s, 1e-9) / W) * W)
            elif e > st[1]:
                st = (st[0], st[0] + math.ceil((e - st[0]) / W) * W)
        return st

    def on_finish(self, sim, job, w, el, now):
        cfg = sim.cfg
        self._init(cfg)
        x = math.log(max(el, 1e-9) / max(job.est_work * w.rel, 1e-9))
        self.ss += x * x
        self.ns += 1
        self.n_done += 1
        if not self.controller or cfg.rdb_kappa <= 0 or self.billing == "always_on":
            return
        if self.pbar is None:
            self.pbar = sum(v.price_s for v in sim.workers) / sum(1.0 / v.rel for v in sim.workers)
        self.ref += job.est_work
        B = cfg.rdb_budget_ratio * self.pbar * self.ref
        C = sum(v.cost for v in sim.workers)
        g = (B - C) / B
        self.lam = min(max(self.lam * math.exp(cfg.rdb_kappa * g), cfg.rdb_lam_min), cfg.rdb_lam_max)
        if self.n_done % 50 == 0:
            self.lam_trace.append((now, self.lam))

    # --- planning ------------------------------------------------------------------------
    def _mcost(self, w, s, r, cfg, plan_lease):
        if self.billing == "always_on":
            return 0.0
        if self.billing == "window":
            return w.price_s * lease_extra(w, s, s + r, cfg.lease_s, plan_lease.get(w.idx))
        return w.price_s * r

    def _pmiss(self, now, s, r, d, sig):
        slack = d - now
        if slack <= 0:
            return 1.0
        z = (math.log(slack) - math.log(max(s - now + r, 1e-9))) / sig
        return 0.5 * math.erfc(z / math.sqrt(2.0))

    def _rt(self, sim, job, w, promised=()):
        r = job.est_work * w.rel
        if self.cal:
            p = sim.partner.get(w.idx)
            busy = p is not None and (sim.workers[p].job is not None or p in promised)
            r = sim.overhead(w) + r * sim.slow_factor(w, busy)
        return r

    def _busy_end(self, sim, w):
        if self.cal:
            return w.start + sim.overhead(w) + w.job.est_work * w.rel * w.slow
        return w.start + w.job.est_work * w.rel

    def _order(self, sim, now):
        from .schedulers import order_edf, order_fifo
        if self.order_name != "EDF":
            return order_fifo(sim, now)
        if not (self.guard and math.isfinite(sim.cfg.rdb_age_s)):
            return order_edf(sim, now)
        ups = [w.rel for w in sim.workers if w.up]
        best = min(ups) if ups else 1.0
        return sorted(sim.queue, key=lambda j: (self._target(sim, j, now, best), j.id))

    def _target(self, sim, job, now, best):
        """Planning deadline. RDB: d_j. RDB-SG, with wait target A and f_j = a_j + A + (runtime on the
        fastest up worker): min(d_j, f_j) while d_j is still reachable, so no job plans to wait longer
        than A however loose its deadline; f_j once d_j is out of reach, so a late job keeps a deadline
        of its own instead of taking only machines nobody else wants."""
        d = job.deadline
        if self.guard and math.isfinite(sim.cfg.rdb_age_s):
            f = job.arrival + sim.cfg.rdb_age_s + job.est_work * best
            if now + job.est_work * best > d:
                return max(d, f)
            return min(d, f)
        return d

    def assign(self, sim, now, idle):
        cfg = sim.cfg
        self._init(cfg)
        ups = [w for w in sim.workers if w.up]
        if not ups:
            return
        idle_set = {w.idx for w in idle}
        avail = {}
        for w in ups:
            if w.job is None:
                avail[w.idx] = now
            else:
                avail[w.idx] = max(now, self._busy_end(sim, w)) if self.reserve else now
        plan_lease = {}
        if self.billing == "window":
            for w in ups:
                plan_lease[w.idx] = self._lease_state(w, cfg.lease_s)
        promised = set()
        sig = self.sigma(cfg)
        queue = self._order(sim, now)
        G = cfg.rdb_guard_s if self.guard else math.inf
        nprot = 0
        if math.isfinite(G):
            prot = sorted((j for j in queue if now - j.arrival >= G), key=lambda j: (j.arrival, j.id))
            if prot:
                ids = {j.id for j in prot}
                queue = prot + [j for j in queue if j.id not in ids]
                nprot = len(prot)
        K = max(1, int(cfg.rdb_k_factor * len(ups)))
        planned = 0
        seats = sim.seats_free
        bud = sim.budget_on
        fastest = min(w.rel for w in ups)
        for pos, job in enumerate(queue):
            protected = pos < nprot
            if not (idle_set - promised) or (planned >= K and not protected):
                break
            if job.lic and seats <= 0:
                continue
            planned += 1
            if protected:
                cands = [w for w in ups if not bud or sim.fits(job, w, now)]
                if not cands:
                    continue
                best = min(cands, key=lambda w: (avail[w.idx] + self._rt(sim, job, w, promised), w.idx))
                if best.idx in idle_set and best.idx not in promised and avail[best.idx] <= now:
                    self._start(sim, job, best, now, idle, idle_set, promised, avail, plan_lease, cfg)
                    seats -= job.lic
                else:
                    avail[best.idx] += self._rt(sim, job, best, promised)
                    promised.add(best.idx)
                continue
            best, best_key, pmin = None, None, 1.0
            dl = self._target(sim, job, now, fastest) if self.guard else job.deadline
            for w in ups:
                s = avail[w.idx]
                r = self._rt(sim, job, w, promised)
                if self.risk:
                    p = self._pmiss(now, s, r, dl, sig)
                else:
                    p = 0.0 if s + r <= dl else 1.0
                pmin = min(pmin, p)
                if bud and not sim.fits(job, w, now):
                    continue
                key = (round(self._mcost(w, s, r, cfg, plan_lease) + self.lam * p, 6), s, s + r, w.idx)
                if best_key is None or key < best_key:
                    best, best_key = w, key
            if pmin > cfg.rdb_lost_p:
                free = [w for w in ups if w.idx in idle_set and w.idx not in promised
                        and (not bud or sim.fits(job, w, now))]
                if free:
                    w = min(free, key=lambda w: (self._mcost(w, now, self._rt(sim, job, w, promised), cfg, plan_lease),
                                                 w.idx))
                    self._start(sim, job, w, now, idle, idle_set, promised, avail, plan_lease, cfg)
                    seats -= job.lic
                continue
            if best is None:
                continue
            if best.idx in idle_set and best.idx not in promised and avail[best.idx] <= now:
                self._start(sim, job, best, now, idle, idle_set, promised, avail, plan_lease, cfg)
                seats -= job.lic
            elif self.reserve:
                r = self._rt(sim, job, best, promised)
                if self.billing == "window":
                    s = avail[best.idx]
                    st = plan_lease.get(best.idx)
                    e = s + r
                    if st is None or s >= st[1]:
                        st = (s, s + math.ceil(r / cfg.lease_s) * cfg.lease_s)
                    elif e > st[1]:
                        st = (st[0], st[0] + math.ceil((e - st[0]) / cfg.lease_s) * cfg.lease_s)
                    plan_lease[best.idx] = st
                avail[best.idx] += r
                promised.add(best.idx)

    def _start(self, sim, job, w, now, idle, idle_set, promised, avail, plan_lease, cfg):
        r = self._rt(sim, job, w, promised)
        if self.billing == "window":
            st = plan_lease.get(w.idx)
            if st is None or now >= st[1]:
                st = (now, now + math.ceil(r / cfg.lease_s) * cfg.lease_s)
            elif now + r > st[1]:
                st = (st[0], st[0] + math.ceil((now + r - st[0]) / cfg.lease_s) * cfg.lease_s)
            plan_lease[w.idx] = st
        idle.remove(w)
        idle_set.discard(w.idx)
        promised.add(w.idx)
        avail[w.idx] = now + r
        sim.start(job, w, now)


def assign_min(C):
    """Minimum-cost assignment of every row of C (n x m, n <= m) to a distinct column; returns the
    column of each row (SciPy's linear_sum_assignment, checked against brute force in the tests)."""
    from scipy.optimize import linear_sum_assignment
    C = np.asarray(C, float)
    assert C.shape[0] <= C.shape[1]
    rows, cols = linear_sum_assignment(C)
    out = np.full(C.shape[0], -1)
    out[rows] = cols
    return out


class Match(RDB):
    BIG = 1e9

    def assign(self, sim, now, idle):
        cfg = sim.cfg
        self._init(cfg)
        from .schedulers import order_edf
        ups = [w for w in sim.workers if w.up]
        if not ups or not idle:
            return
        busy = [w for w in ups if w.job is not None]
        sig = self.sigma(cfg)
        K = max(1, int(cfg.rdb_k_factor * len(ups)))
        seats = sim.seats_free
        cands = []
        for job in order_edf(sim, now):
            if len(cands) >= K:
                break
            if job.lic:
                if seats <= 0:
                    continue
                seats -= 1
            cands.append(job)
        if not cands:
            return
        n, m, nb = len(cands), len(idle), len(busy)
        # columns: idle workers (start now), busy workers (one reservation each, start at the
        # estimated end of the running attempt), one "defer" column per job
        C = np.full((n, m + nb + n), self.BIG)
        bud = sim.budget_on
        cols_w = [(w, now) for w in idle] + [(w, max(now, w.start + w.job.est_work * w.rel)) for w in busy]
        for i, job in enumerate(cands):
            row, pmin = [], 1.0
            for c, (w, s) in enumerate(cols_w):
                r = job.est_work * w.rel
                p = self._pmiss(now, s, r, job.deadline, sig)
                pmin = min(pmin, p)
                if not bud or sim.fits(job, w, now):
                    row.append((c, w.price_s * r + self.lam * p))
            lost = pmin > cfg.rdb_lost_p
            for c, v in row:
                if c < m or not lost:
                    C[i, c] = v
            C[i, m + nb + i] = self.BIG / 2
        cols = assign_min(C)
        for i, job in enumerate(cands):
            c = cols[i]
            if c < m and C[i, c] < self.BIG:
                w = idle[c]
                # under a budget, an earlier start in this event may have used the headroom
                if w.job is None and (not bud or sim.fits(job, w, now)):
                    sim.start(job, w, now)
        idle[:] = [w for w in idle if w.job is None]


V1 = ("RDB", "RDB-W", "RDB-A", "RDB-noRes", "RDB-noRisk", "RDB-fixLam", "RDB-FIFO", "RDB-noSigma")

VARIANTS = {
    "RDB": dict(),
    "RDB-W": dict(billing="window"),
    "RDB-A": dict(billing="always_on"),
    "RDB-noRes": dict(reserve=False),
    "RDB-noRisk": dict(risk=False),
    "RDB-fixLam": dict(controller=False),
    "RDB-FIFO": dict(order="FIFO"),
    "RDB-noSigma": dict(sigma_online=False),
    "RDB-SG": dict(guard=True),
    "RDB-SG-Cal": dict(guard=True, cal=True),
    "RDB-Cal": dict(cal=True),
    "MATCH": dict(),
}


def make(name):
    cls = Match if name == "MATCH" else RDB
    return lambda: cls(name=name, **VARIANTS[name])
