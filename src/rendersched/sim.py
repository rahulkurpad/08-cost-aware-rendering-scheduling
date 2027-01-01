import heapq
import math

import numpy as np

from .schedulers import SCHEDULERS
from .workload import make_fleet, make_jobs

ARR, FIN, FAIL, REP = 0, 1, 2, 3


class Sim:
    """Discrete-event farm simulator.

    Optional parts, all off by default (the defaults reproduce the earlier revision exactly):
    - calibrated timing: a fixed overhead per attempt by device class, and same-host interference
      (cfg.cohost pairs CPU worker k with GPU worker k; a running attempt is slowed by interf_cpu or
      interf_gpu while its partner is busy; progress is tracked so a partner starting or stopping
      changes the remaining time).
    - hard budget (cfg.budget_beta > 0): the cap is beta times the sum, over arrived jobs, of each
      job's cheapest estimated cost on any worker (a budget for the period that grows with the work
      submitted). A job is admitted at arrival only if billed cost, the estimated cost of running
      attempts, the cheapest cost of every admitted queued job and its own cheapest cost fit under
      the cap; otherwise it is rejected ("reject", "degrade") or held and re-checked at every event
      ("delay"). Every estimated cost in these checks is multiplied by 1 + gamma, the overrun of
      billed over estimated cost learned online from finished attempts (failed attempts count as
      billed with no estimate); gamma = 0.10 until 20 attempts end. A start is allowed only if it
      keeps that reserve under the cap. Under "degrade" a start on a machine dearer than the job's
      cheapest must also leave every other queued job its full allowance (beta times its cheapest
      cost), so speed is bought only from surplus and the queue is served on cheap machines rather
      than rejected. Schedulers that cannot afford their preferred machine fall back to the cheapest
      affordable idle one (schedulers.py) or wait. When nothing runs, nothing will
      arrive and no queued job fits any worker, the remaining jobs are rejected, since the
      headroom can no longer grow.
    """

    def __init__(self, seed, cfg, sched_name, hosts, scenes, jobs=None, workers=None):
        self.cfg = cfg
        self.workers = workers if workers is not None else make_fleet(seed, cfg, hosts)
        self.jobs = jobs if jobs is not None else make_jobs(seed, cfg, self.workers, scenes)
        self.sched = SCHEDULERS[sched_name]()
        self.queue = []
        self.seats_free = cfg.license_seats
        self.heap = []
        self.seq = 0
        self.now = 0.0
        self.done = 0
        self.failures = 0
        self.seat_time = 0.0
        self.max_seats_used = 0
        self.rngs = [np.random.default_rng([seed, 7, w.idx]) for w in self.workers]
        self.partner = {}
        if cfg.cohost:
            cpus = [w for w in self.workers if w.cls == "CPU"]
            gpus = [w for w in self.workers if w.cls != "CPU"]
            for c, g in zip(cpus, gpus):
                self.partner[c.idx], self.partner[g.idx] = g.idx, c.idx
        self.budget_on = cfg.budget_beta > 0
        self.cap = 0.0
        self.cmin = {}
        self.reserve = 0.0
        self.deferred = []
        self.rejected = 0
        self.rejected_end = 0
        self.arr_left = len(self.jobs)
        self.max_over = 0.0
        self.est_sum = 0.0
        self.act_sum = 0.0
        self.n_att = 0
        self._ver = 0
        self._cc = (None, None, 0.0)

    def push(self, t, kind, a, b=0):
        self.seq += 1
        heapq.heappush(self.heap, (t, self.seq, kind, a, b))

    def _next_fail(self, w, t):
        if self.cfg.fail_mult <= 0:
            return
        mean = self.cfg.mtbf_h * 3600.0 / self.cfg.fail_mult
        rng = self.rngs[w.idx]
        up = float(rng.exponential(mean))
        rep = float(np.exp(rng.normal(np.log(self.cfg.repair_median_s), self.cfg.repair_sigma)))
        self.push(t + up, FAIL, w.idx, rep)

    # --- timing model --------------------------------------------------------------------------
    def overhead(self, w):
        return self.cfg.overhead_cpu_s if w.cls == "CPU" else self.cfg.overhead_gpu_s

    def partner_busy(self, w):
        p = self.partner.get(w.idx)
        return p is not None and self.workers[p].job is not None

    def slow_factor(self, w, partner_busy):
        if not partner_busy:
            return 1.0
        return self.cfg.interf_cpu if w.cls == "CPU" else self.cfg.interf_gpu

    def _reslow(self, idx, now):
        p = self.workers[idx]
        if p.job is None:
            return
        new = self.slow_factor(p, self.partner_busy(p))
        if new == p.slow:
            return
        p.rem -= (now - p.seg_t) / p.slow
        p.seg_t = now
        p.slow = new
        p.token += 1
        self.push(now + p.rem * p.slow, FIN, p.idx, p.token)

    # --- budget --------------------------------------------------------------------------------
    def est_rt(self, job, w):
        r = job.est_work * w.rel
        if getattr(self.sched, "cal", False):
            r = self.overhead(w) + r * self.slow_factor(w, self.partner_busy(w))
        return r

    def est_cost(self, job, w):
        return w.price_s * self.est_rt(job, w)

    GAMMA0, N0 = 0.10, 20

    def gamma(self):
        if self.n_att < self.N0 or self.est_sum <= 0:
            return self.GAMMA0
        return max(0.0, self.act_sum / self.est_sum - 1.0)

    def committed(self, now):
        # cached per event: it changes only when an attempt starts or ends (self._ver) or time moves
        if self._cc[0] == now and self._cc[1] == self._ver:
            return self._cc[2]
        g = 1.0 + self.gamma()
        c = 0.0
        for w in self.workers:
            c += w.cost
            if w.job is not None:
                c += max(w.est_att * g, (now - w.start) * w.price_s)
        self._cc = (now, self._ver, c)
        return c

    def fits(self, job, w, now):
        if not self.budget_on:
            return True
        # job is queued, so its own cheapest cost is part of the reserve
        return self.affordable(job, self.est_cost(job, w), self.limits(job, now))

    def limits(self, job, now):
        """Largest estimated attempt cost the queued job may start with now: (cheapest-machine limit,
        dearer-machine limit). They differ only under "degrade", where a dearer machine may not use
        the allowance of the other queued jobs."""
        cm = self.cmin[job.id]
        g = 1.0 + self.gamma()
        room = (self.cap + 1e-9 - self.committed(now)) / g
        others = self.reserve - cm
        dear = room - others * (self.cfg.budget_beta if self.cfg.budget_policy == "degrade" else 1.0)
        return room - others, dear

    def affordable(self, job, c, lim):
        return c <= (lim[1] if c > self.cmin[job.id] * (1.0 + 1e-9) else lim[0])

    def _enqueue(self, job):
        self.queue.append(job)
        if self.budget_on:
            self.reserve += self.cmin[job.id]

    def _admit_ok(self, job, now):
        return self.committed(now) + (1.0 + self.gamma()) * (self.reserve + self.cmin[job.id]) <= self.cap + 1e-9

    def _admit(self, job):
        self._enqueue(job)

    def headroom(self, now):
        """Cap left after billed cost, running attempts and the reserve of queued jobs (all with the margin)."""
        return self.cap - self.committed(now) - (1.0 + self.gamma()) * self.reserve

    def _arrive(self, job, now):
        cfg = self.cfg
        if not self.budget_on:
            self.queue.append(job)
            return
        costs = [(self.est_cost(job, w), now + self.est_rt(job, w) <= job.deadline) for w in self.workers]
        cm = min(c for c, _ in costs)
        self.cmin[job.id] = cm
        self.cap += cfg.budget_beta * cm
        job.dl_infeasible = not any(ok for _, ok in costs)
        job.bud_infeasible = not any(ok and c <= cfg.budget_beta * cm + 1e-12 for c, ok in costs)
        if self._admit_ok(job, now):
            self._admit(job)
        elif cfg.budget_policy == "delay":
            job.deferred = True
            self.deferred.append(job)
        else:
            self._reject(job)

    def _reject(self, job, end=False):
        job.rejected = True
        self.done += 1
        self.rejected += 1
        self.rejected_end += int(end)

    def _budget_events(self, now):
        if self.deferred:
            keep = []
            for j in sorted(self.deferred, key=lambda j: (j.deadline, j.id)):
                if self._admit_ok(j, now):
                    self._admit(j)
                else:
                    keep.append(j)
            self.deferred = keep
        if self.arr_left == 0 and all(w.job is None for w in self.workers) and (self.queue or self.deferred):
            pend = self.queue + self.deferred
            # held jobs left in self.deferred were just found not admittable
            if not any(self.fits(j, w, now) for j in self.queue for w in self.workers):
                for j in pend:
                    self._reject(j, end=True)
                self.queue, self.deferred, self.reserve = [], [], 0.0

    # --- attempts ------------------------------------------------------------------------------
    def start(self, job, w, now):
        assert w.up and w.job is None
        if self.budget_on:
            assert self.fits(job, w, now)
            self.reserve -= self.cmin[job.id]
            w.est_att = self.est_cost(job, w)
            self._ver += 1
        self.queue.remove(job)
        if job.lic:
            assert self.seats_free > 0
            self.seats_free -= 1
            self.max_seats_used = max(self.max_seats_used, self.cfg.license_seats - self.seats_free)
        if job.first_start is None:
            job.first_start = now
        job.attempts += 1
        w.job = job
        w.token += 1
        w.start = now
        dur = job.work * w.rel * float(np.exp(job.eps[w.idx]))
        if self.cfg.overhead_cpu_s or self.cfg.overhead_gpu_s:
            dur += self.overhead(w)
        if self.partner:
            w.rem, w.seg_t = dur, now
            w.slow = self.slow_factor(w, self.partner_busy(w))
            self.push(now + dur * w.slow, FIN, w.idx, w.token)
            if w.idx in self.partner:
                self._reslow(self.partner[w.idx], now)
        else:
            self.push(now + dur, FIN, w.idx, w.token)

    def _release(self, w, now, failed):
        job = w.job
        el = now - w.start
        c = el * w.price_s
        w.busy_time += el
        w.spans.append((w.start, now))
        w.cost += c
        job.cost += c
        if job.lic:
            self.seats_free += 1
            self.seat_time += el
        if failed:
            w.wasted_cost += c
            job.wasted += c
        w.job = None
        w.slow = 1.0
        if w.idx in self.partner:
            self._reslow(self.partner[w.idx], now)
        if self.budget_on:
            self._ver += 1
            self.n_att += 1
            self.act_sum += c
            if not failed:
                self.est_sum += w.est_att
        if self.budget_on and self.cap > 0:
            billed = sum(v.cost for v in self.workers)
            self.max_over = max(self.max_over, (billed - self.cap) / self.cap)
        return job, el

    def run(self):
        for j in self.jobs:
            self.push(j.arrival, ARR, j.id)
        for w in self.workers:
            self._next_fail(w, 0.0)
        n = len(self.jobs)
        while self.heap and self.done < n:
            t, _, kind, a, b = heapq.heappop(self.heap)
            self.now = t
            if kind == ARR:
                self.arr_left -= 1
                self._arrive(self.jobs[a], t)
            elif kind == FIN:
                w = self.workers[a]
                if w.job is None or w.token != b:
                    continue
                job, el = self._release(w, t, False)
                job.finish = t
                job.final_service = el
                self.done += 1
                hook = getattr(self.sched, "on_finish", None)
                if hook is not None:
                    hook(self, job, w, el, t)
            elif kind == FAIL:
                w = self.workers[a]
                self.failures += 1
                if w.job is not None:
                    job, _ = self._release(w, t, True)
                    w.token += 1
                    self._enqueue(job)
                w.up = False
                w.downs.append((t, t + b))
                self.push(t + b, REP, a)
            else:
                w = self.workers[a]
                w.up = True
                self._next_fail(w, t)
            if self.budget_on:
                self._budget_events(t)
            idle = [w for w in self.workers if w.up and w.job is None]
            if idle and self.queue:
                self.sched.assign(self, t, idle)
        if self.budget_on and self.done < n:
            raise RuntimeError("simulation stopped with unfinished jobs")
        return self
