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
"""
import math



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
                 controller=True, name="RDB"):
        self.billing, self.reserve, self.risk = billing, reserve, risk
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
                avail[w.idx] = max(now, w.start + w.job.est_work * w.rel) if self.reserve else now
        plan_lease = {}
        if self.billing == "window":
            for w in ups:
                plan_lease[w.idx] = self._lease_state(w, cfg.lease_s)
        promised = set()
        sig = self.sigma(cfg)
        from .schedulers import order_edf, order_fifo
        queue = order_edf(sim, now) if self.order_name == "EDF" else order_fifo(sim, now)
        K = max(1, int(cfg.rdb_k_factor * len(ups)))
        planned = 0
        seats = sim.seats_free
        for job in queue:
            if planned >= K or not (idle_set - promised):
                break
            if job.lic and seats <= 0:
                continue
            planned += 1
            best, best_key, pmin = None, None, 1.0
            for w in ups:
                s = avail[w.idx]
                r = job.est_work * w.rel
                if self.risk:
                    p = self._pmiss(now, s, r, job.deadline, sig)
                else:
                    p = 0.0 if s + r <= job.deadline else 1.0
                pmin = min(pmin, p)
                key = (round(self._mcost(w, s, r, cfg, plan_lease) + self.lam * p, 6), s, s + r, w.idx)
                if best_key is None or key < best_key:
                    best, best_key = w, key
            if pmin > cfg.rdb_lost_p:
                free = [w for w in ups if w.idx in idle_set and w.idx not in promised]
                if free:
                    w = min(free, key=lambda w: (self._mcost(w, now, job.est_work * w.rel, cfg, plan_lease), w.idx))
                    self._start(sim, job, w, now, idle, idle_set, promised, avail, plan_lease, cfg)
                    seats -= job.lic
                continue
            if best.idx in idle_set and best.idx not in promised and avail[best.idx] <= now:
                self._start(sim, job, best, now, idle, idle_set, promised, avail, plan_lease, cfg)
                seats -= job.lic
            elif self.reserve:
                r = job.est_work * best.rel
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
        r = job.est_work * w.rel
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


VARIANTS = {
    "RDB": dict(),
    "RDB-W": dict(billing="window"),
    "RDB-A": dict(billing="always_on"),
    "RDB-noRes": dict(reserve=False),
    "RDB-noRisk": dict(risk=False),
    "RDB-fixLam": dict(controller=False),
    "RDB-FIFO": dict(order="FIFO"),
    "RDB-noSigma": dict(sigma_online=False),
}


def make(name):
    return lambda: RDB(name=name, **VARIANTS[name])
