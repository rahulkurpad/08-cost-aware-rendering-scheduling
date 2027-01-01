from dataclasses import dataclass, field

import numpy as np

from .data import class_pools


@dataclass
class Worker:
    idx: int
    cls: str
    host: str
    rel: float
    sd: float
    price_s: float
    up: bool = True
    job: object = None
    token: int = 0
    start: float = 0.0
    busy_time: float = 0.0
    spans: list = field(default_factory=list)
    downs: list = field(default_factory=list)
    cost: float = 0.0
    wasted_cost: float = 0.0
    rem: float = 0.0
    seg_t: float = 0.0
    slow: float = 1.0
    est_att: float = 0.0


class Job:
    __slots__ = ("id", "user", "scene", "batch", "arrival", "work", "est_work", "deadline",
                 "lic", "eps", "attempts", "first_start", "finish", "final_service", "cost",
                 "wasted", "rejected", "deferred", "dl_infeasible", "bud_infeasible")

    def __init__(self, **kw):
        for k in self.__slots__:
            setattr(self, k, None)
        self.attempts = 0
        self.cost = 0.0
        self.wasted = 0.0
        self.rejected = False
        self.deferred = False
        for k, v in kw.items():
            setattr(self, k, v)


def make_fleet(seed, cfg, hosts):
    rng = np.random.default_rng([seed, 11])
    pools = class_pools(hosts)
    workers = []
    for cls, n in cfg.fleet:
        pool = pools[cls]
        for _ in range(n):
            h = pool[int(rng.integers(len(pool)))]
            rel, sd = (1.0, 0.0) if cfg.homog else (h["rel"], min(max(h["sd"], 0.05), 0.5))
            workers.append(Worker(idx=len(workers), cls=cls, host=h["host"], rel=rel, sd=sd,
                                  price_s=cfg.price_s(cls)))
    return workers


def make_jobs(seed, cfg, workers, scenes):
    """Synthetic arrivals over public scene runtimes. Batches arrive as a Poisson process
    scaled so that offered load equals cfg.load of the fleet's reference-speed capacity."""
    rng = np.random.default_rng([seed, 23])
    names = sorted(scenes)
    shares = np.array(cfg.user_shares, float)
    shares /= shares.sum()
    nw = len(workers)
    sds = np.array([w.sd for w in workers])
    jobs, batches = [], []
    while len(jobs) < cfg.n_jobs:
        u = int(rng.choice(len(shares), p=shares))
        sc = names[int(rng.integers(len(names)))]
        size = int(rng.geometric(1.0 / cfg.batch_mean))
        size = min(size, cfg.batch_max, cfg.n_jobs - len(jobs))
        lic = bool(rng.random() < cfg.license_frac)
        f_b = float(np.exp(rng.uniform(np.log(cfg.deadline_f_lo), np.log(cfg.deadline_f_hi))))
        mu = cfg.size_mu + (cfg.heavy_user_mu_shift if u == 0 else 0.0)
        bj = []
        for _ in range(size):
            m = float(np.clip(np.exp(rng.normal(mu, cfg.size_sigma)), cfg.size_min, cfg.size_max))
            work = m * scenes[sc]
            est = work * float(np.exp(rng.normal(0.0, cfg.est_sigma)))
            f = f_b * float(np.exp(rng.normal(0.0, 0.2)))
            eps = rng.normal(0.0, 1.0, nw) * sds
            slack_work = work if cfg.deadline_mode == "size" else float(np.exp(cfg.size_mu)) * scenes[sc]
            bj.append(Job(id=len(jobs) + len(bj), user=u, scene=sc, batch=len(batches), work=work,
                          est_work=est, lic=lic, eps=eps,
                          deadline=cfg.deadline_base_s + cfg.deadline_mult * f * slack_work))
        batches.append(bj)
        jobs.extend(bj)
    cap = sum(1.0 / w.rel for w in workers)
    mean_batch_work = sum(j.work for j in jobs) / len(batches)
    gap_mean = mean_batch_work / (cfg.load * cap)
    t = 0.0
    for bj in batches:
        t += float(rng.exponential(gap_mean))
        for j in bj:
            j.arrival = t
            j.deadline += t
    return jobs
