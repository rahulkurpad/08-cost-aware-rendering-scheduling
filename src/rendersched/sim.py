import heapq

import numpy as np

from .schedulers import SCHEDULERS
from .workload import make_fleet, make_jobs

ARR, FIN, FAIL, REP = 0, 1, 2, 3


class Sim:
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

    def start(self, job, w, now):
        assert w.up and w.job is None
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
                self.queue.append(self.jobs[a])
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
                    self.queue.append(job)
                w.up = False
                w.downs.append((t, t + b))
                self.push(t + b, REP, a)
            else:
                w = self.workers[a]
                w.up = True
                self._next_fail(w, t)
            idle = [w for w in self.workers if w.up and w.job is None]
            if idle and self.queue:
                self.sched.assign(self, t, idle)
        return self
