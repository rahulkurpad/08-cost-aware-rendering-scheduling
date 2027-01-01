from dataclasses import dataclass, replace

CLASS_PRICE_PER_HOUR = {"CPU": 1.0, "OPENCL": 2.0, "CUDA": 2.5, "OPTIX": 3.0}


@dataclass(frozen=True)
class Config:
    n_jobs: int = 1200
    load: float = 0.85
    fleet: tuple = (("CPU", 6), ("CUDA", 3), ("OPTIX", 2), ("OPENCL", 1))
    price_per_hour: tuple = tuple(sorted(CLASS_PRICE_PER_HOUR.items()))
    gpu_price_mult: float = 1.0
    user_shares: tuple = (0.45, 0.25, 0.15, 0.10, 0.05)
    user_weights: tuple = (1.0, 1.0, 1.0, 1.0, 1.0)
    heavy_user_mu_shift: float = 0.4
    size_mu: float = 0.69
    size_sigma: float = 0.9
    size_min: float = 0.25
    size_max: float = 30.0
    batch_mean: float = 6.0
    batch_max: int = 40
    license_frac: float = 0.25
    license_seats: int = 4
    deadline_base_s: float = 600.0
    deadline_f_lo: float = 1.0
    deadline_f_hi: float = 6.0
    deadline_mult: float = 1.0
    deadline_mode: str = "size"
    est_sigma: float = 0.25
    fail_mult: float = 1.0
    mtbf_h: float = 12.0
    repair_median_s: float = 900.0
    repair_sigma: float = 0.5
    starve_s: float = 7200.0
    bsd_tau_s: float = 60.0
    fair_halflife_s: float = 21600.0
    cost_tau: float = 1.25
    cost_theta: float = 1.0
    homog: bool = False
    lease_s: float = 3600.0
    rdb_lambda0: float = 2.0
    rdb_kappa: float = 0.05
    rdb_budget_ratio: float = 0.88
    rdb_lam_min: float = 0.01
    rdb_lam_max: float = 100.0
    rdb_sigma0: float = 0.25
    rdb_lost_p: float = 0.95
    rdb_k_factor: float = 2.0
    # starvation guard (RDB-SG only): wait target for late jobs and hard maximum-wait guard, seconds; inf = off
    rdb_age_s: float = float("inf")
    rdb_guard_s: float = float("inf")
    # calibrated timing (all off by default): fixed seconds per attempt and same-host slowdown factors
    overhead_cpu_s: float = 0.0
    overhead_gpu_s: float = 0.0
    cohost: bool = False
    interf_cpu: float = 1.0
    interf_gpu: float = 1.0
    # hard budget: cap = beta * sum over arrived jobs of the cheapest estimated cost; 0 = off
    budget_beta: float = 0.0
    budget_policy: str = "reject"

    def price_s(self, cls):
        p = dict(self.price_per_hour)[cls]
        if cls != "CPU":
            p *= self.gpu_price_mult
        return p / 3600.0

    def with_(self, **kw):
        return replace(self, **kw)
