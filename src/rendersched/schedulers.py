"""Schedulers as a grid of queue order x machine rule.

Orders: FIFO, SJF, EDF (deadline-aware), FAIR (least decayed usage per weight first).
Rules: FAST (fastest idle worker), CHEAP (cheapest idle worker, never waits),
COST (cheapest worker that meets the deadline, may wait for a cheaper busy one).
The legacy names used in the paper are aliases of grid cells.
"""


def _startable(sim, job):
    return (not job.lic) or sim.seats_free > 0


def _budget_pick(sim, now, job, idle, w):
    """Under a hard budget, keep the rule's choice if it fits; otherwise degrade to the cheapest idle
    worker that fits (possibly missing the deadline); if none fits, the job waits."""
    if w is None or not sim.budget_on:
        return w
    lim = sim.limits(job, now)
    if sim.affordable(job, sim.est_cost(job, w), lim):
        return w
    ok = [(c, x.idx, x) for x in idle for c in (sim.est_cost(job, x),) if sim.affordable(job, c, lim)]
    return min(ok)[2] if ok else None


def _fastest(idle, job):
    return min(idle, key=lambda w: (job.est_work * w.rel, w.idx))


def order_fifo(sim, now):
    return sorted(sim.queue, key=lambda j: (j.arrival, j.id))


def order_sjf(sim, now):
    return sorted(sim.queue, key=lambda j: (j.est_work, j.arrival, j.id))


def order_edf(sim, now):
    """Earliest deadline first; jobs that cannot meet their deadline even on the fastest up worker go last."""
    ups = [w.rel for w in sim.workers if w.up]
    best = min(ups) if ups else 1.0
    return sorted(sim.queue, key=lambda j: (now + j.est_work * best > j.deadline, j.deadline, j.id))


def pick_fast(sim, now, job, idle, ahead):
    return _fastest(idle, job)


def pick_cheap(sim, now, job, idle, ahead):
    return min(idle, key=lambda w: (job.est_work * w.rel * w.price_s, w.idx))


def pick_cost(sim, now, job, idle, ahead):
    """Cheapest idle worker that meets the deadline. Defers for a cheaper busy worker only when the
    estimated delay (remaining time of the cheaper busy workers plus the jobs ahead) leaves slack."""
    cfg = sim.cfg
    ups = [w for w in sim.workers if w.up]

    def cost(w):
        return job.est_work * w.rel * w.price_s

    def rt(w):
        return job.est_work * w.rel

    feas = [w for w in idle if now + rt(w) <= job.deadline]
    if feas:
        w = min(feas, key=lambda w: (cost(w), w.idx))
        cheaper = [c for c in ups if c.job is not None and cost(c) * cfg.cost_tau < cost(w)]
        if not cheaper:
            return w
        rem = min(max(c.start + c.job.est_work * c.rel - now, 0.0) for c in cheaper)
        rt_c = min(rt(c) for c in cheaper)
        delay = rem + ahead / len(cheaper) * rt_c
        if delay + (1.0 + cfg.cost_theta) * rt_c <= job.deadline - now:
            return None
        return w
    if any(now + rt(w) <= job.deadline for w in ups):
        return None
    return min(idle, key=lambda w: (cost(w), w.idx))


ORDERS = {"FIFO": order_fifo, "SJF": order_sjf, "EDF": order_edf}
RULES = {"FAST": pick_fast, "CHEAP": pick_cheap, "COST": pick_cost}


class Combo:
    def __init__(self, order, rule):
        self.order_name, self.rule_name = order, rule
        self.name = f"{order}-{rule}"
        self.pick = RULES[rule]
        self.usage, self.t = {}, {}

    def _usage(self, u, now, hl):
        v = self.usage.get(u, 0.0)
        dt = now - self.t.get(u, now)
        return v * 0.5 ** (dt / hl) if dt > 0 else v

    def _fair_order(self, sim, now):
        hl, wts = sim.cfg.fair_halflife_s, sim.cfg.user_weights
        return sorted(sim.queue, key=lambda j: (self._usage(j.user, now, hl) / wts[j.user], j.user, j.arrival, j.id))

    def order(self, sim, now):
        if self.order_name == "FAIR":
            return self._fair_order(sim, now)
        return ORDERS[self.order_name](sim, now)

    def assign(self, sim, now, idle):
        if self.order_name == "FAIR":
            return self._assign_fair(sim, now, idle)
        queued = self.order(sim, now)
        started = 0
        for pos, job in enumerate(queued):
            if not idle:
                break
            if not _startable(sim, job):
                continue
            w = _budget_pick(sim, now, job, idle, self.pick(sim, now, job, idle, pos - started))
            if w is None:
                continue
            idle.remove(w)
            sim.start(job, w, now)
            started += 1

    def _assign_fair(self, sim, now, idle):
        hl = sim.cfg.fair_halflife_s
        while idle:
            for pos, job in enumerate(self._fair_order(sim, now)):
                if not _startable(sim, job):
                    continue
                w = _budget_pick(sim, now, job, idle, self.pick(sim, now, job, idle, pos))
                if w is None:
                    continue
                idle.remove(w)
                self.usage[job.user] = self._usage(job.user, now, hl) + job.est_work
                self.t[job.user] = now
                sim.start(job, w, now)
                break
            else:
                return


def _mk(o, r):
    return lambda: Combo(o, r)


ALIASES = {"FIFO": ("FIFO", "FAST"), "SJF": ("SJF", "FAST"), "DEADLINE": ("EDF", "FAST"),
           "COST": ("FIFO", "COST"), "FAIR": ("FAIR", "FAST"), "COSTGREEDY": ("FIFO", "CHEAP")}
SCHEDULERS = {k: _mk(*v) for k, v in ALIASES.items()}
GRID_ORDERS = ("FIFO", "SJF", "EDF", "FAIR")
GRID_RULES = ("FAST", "CHEAP", "COST")
GRID = [f"{o}-{r}" for o in GRID_ORDERS for r in GRID_RULES]
EXTRA_GRID = [g for g in GRID if tuple(g.split("-")) not in ALIASES.values()]
for _g in EXTRA_GRID:
    SCHEDULERS[_g] = _mk(*_g.split("-"))
MAIN = ["FIFO", "SJF", "DEADLINE", "COST", "FAIR"]
ALIAS_OF = {f"{o}-{r}": k for k, (o, r) in ALIASES.items()}

from .rdb import V1 as _RDB_V1, VARIANTS as _RDB_VARIANTS, make as _rdb_make  # noqa: E402

RDB_NAMES = [n for n in _RDB_VARIANTS if n in _RDB_V1]
for _n in _RDB_VARIANTS:
    SCHEDULERS[_n] = _rdb_make(_n)
