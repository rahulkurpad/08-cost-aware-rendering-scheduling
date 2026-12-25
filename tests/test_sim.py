import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from rendersched.config import Config
from rendersched.schedulers import SCHEDULERS, MAIN
from rendersched.sim import Sim
from rendersched.stats import boot_ci, paired_diff_ci
from rendersched.workload import Job, Worker, make_fleet, make_jobs

SCENES = {"a": 100.0, "b": 300.0}


def hosts():
    out = []
    for cls, base in (("CPU", 1.5), ("CUDA", 0.7), ("OPTIX", 0.25), ("OPENCL", 0.9)):
        for i in range(40):
            out.append(dict(host=f"{cls}{i}", dtype=cls, dev=cls, version="x", rel=base * (0.8 + 0.01 * i), sd=0.2, n=5))
    return out


def small_cfg(**kw):
    kw.setdefault("n_jobs", 150)
    return Config(fleet=(("CPU", 2), ("CUDA", 1), ("OPTIX", 1)), **kw)


def manual(cfg, sched, specs, rels=(1.0,), prices=None):
    """Hand-built scenario: specs = list of dict(arrival, work, user, deadline, lic)."""
    workers = [Worker(idx=i, cls="CPU", host=f"w{i}", rel=r, sd=0.0, price_s=(prices[i] if prices else 1.0)) for i, r in enumerate(rels)]
    jobs = []
    for i, s in enumerate(specs):
        jobs.append(Job(id=i, user=s.get("user", 0), scene="a", batch=i, arrival=s["arrival"], work=s["work"],
                        est_work=s["work"], deadline=s.get("deadline", 1e9), lic=s.get("lic", False),
                        eps=np.zeros(len(workers))))
    return Sim(0, cfg.with_(fail_mult=0.0), sched, None, None, jobs=jobs, workers=workers).run()


def test_fifo_single_worker_hand_computed():
    sim = manual(Config(), "FIFO", [dict(arrival=0, work=10), dict(arrival=1, work=5), dict(arrival=2, work=1)])
    f = [j.finish for j in sim.jobs]
    assert f == [10.0, 15.0, 16.0]
    assert sim.workers[0].cost == pytest.approx(16.0)


def test_sjf_picks_shortest_after_first():
    sim = manual(Config(), "SJF", [dict(arrival=0, work=10), dict(arrival=1, work=8), dict(arrival=2, work=1)])
    assert [j.finish for j in sim.jobs] == [10.0, 19.0, 11.0]


def test_deadline_demotes_hopeless_job():
    specs = [dict(arrival=0, work=10, deadline=100), dict(arrival=1, work=5, deadline=3),
             dict(arrival=1, work=5, deadline=30)]
    sim = manual(Config(), "DEADLINE", specs)
    assert sim.jobs[2].finish < sim.jobs[1].finish


def test_fair_share_alternates_users():
    specs = [dict(arrival=0, work=10, user=0)] + [dict(arrival=0.1, work=10, user=0) for _ in range(3)] + [dict(arrival=0.2, work=10, user=1)]
    sim = manual(Config(), "FAIR", specs)
    assert sim.jobs[4].finish < sim.jobs[2].finish


def test_cost_aware_prefers_cheaper_per_job_worker():
    cfg = Config()
    specs = [dict(arrival=0, work=100, deadline=1e9)]
    sim = manual(cfg, "COST", specs, rels=(1.0, 0.5), prices=(1.0, 4.0))
    assert sim.workers[0].busy_time > 0 and sim.workers[1].busy_time == 0


def test_cost_aware_meets_tight_deadline_with_fast_worker():
    specs = [dict(arrival=0, work=100, deadline=60)]
    sim = manual(Config(), "COST", specs, rels=(1.0, 0.5), prices=(1.0, 4.0))
    assert sim.jobs[0].finish == pytest.approx(50.0)


def test_license_limit_serialises_licensed_jobs():
    cfg = Config(license_seats=1)
    specs = [dict(arrival=0, work=10, lic=True), dict(arrival=0, work=10, lic=True)]
    sim = manual(cfg, "FIFO", specs, rels=(1.0, 1.0))
    assert sorted(j.finish for j in sim.jobs) == [10.0, 20.0]
    assert sim.max_seats_used == 1


def test_license_does_not_block_unlicensed_backfill():
    cfg = Config(license_seats=1)
    specs = [dict(arrival=0, work=10, lic=True), dict(arrival=0, work=10, lic=True), dict(arrival=0, work=5)]
    sim = manual(cfg, "FIFO", specs, rels=(1.0, 1.0))
    assert sim.jobs[2].finish == pytest.approx(5.0) or sim.jobs[2].finish == pytest.approx(15.0)
    assert sim.jobs[2].finish < 20.0


@pytest.mark.parametrize("sched", list(SCHEDULERS))
def test_all_jobs_finish_and_accounting(sched):
    cfg = small_cfg(fail_mult=2.0)
    sim = Sim(3, cfg, sched, hosts(), SCENES).run()
    assert all(j.finish is not None for j in sim.jobs)
    assert all(j.finish > j.arrival and j.first_start >= j.arrival for j in sim.jobs)
    total = sum(w.cost for w in sim.workers)
    assert total == pytest.approx(sum(j.cost for j in sim.jobs))
    assert sum(w.busy_time * w.price_s for w in sim.workers) == pytest.approx(total)
    assert sim.max_seats_used <= cfg.license_seats
    assert sim.seats_free == cfg.license_seats
    for j in sim.jobs:
        assert j.final_service > 0


@pytest.mark.parametrize("sched", list(SCHEDULERS))
def test_deterministic(sched):
    a = Sim(5, small_cfg(), sched, hosts(), SCENES).run()
    b = Sim(5, small_cfg(), sched, hosts(), SCENES).run()
    assert [j.finish for j in a.jobs] == [j.finish for j in b.jobs]


def test_paired_workloads_identical_across_schedulers():
    a = Sim(7, small_cfg(), "FIFO", hosts(), SCENES)
    b = Sim(7, small_cfg(), "SJF", hosts(), SCENES)
    assert [(j.arrival, j.work, j.deadline) for j in a.jobs] == [(j.arrival, j.work, j.deadline) for j in b.jobs]
    assert [w.rel for w in a.workers] == [w.rel for w in b.workers]


def test_failures_requeue_and_waste_cost():
    cfg = small_cfg(fail_mult=20.0)
    sim = Sim(11, cfg, "FIFO", hosts(), SCENES).run()
    assert sim.failures > 0
    assert sum(j.attempts - 1 for j in sim.jobs) > 0
    assert sum(w.wasted_cost for w in sim.workers) > 0
    assert sum(w.wasted_cost for w in sim.workers) <= sum(w.cost for w in sim.workers)


def test_no_failures_when_multiplier_zero():
    sim = Sim(11, small_cfg(fail_mult=0.0), "FIFO", hosts(), SCENES).run()
    assert sim.failures == 0 and all(j.attempts == 1 for j in sim.jobs)


def test_offered_load_matches_target():
    cfg = small_cfg(n_jobs=3000, load=0.7)
    workers = make_fleet(1, cfg, hosts())
    jobs = make_jobs(1, cfg, workers, SCENES)
    cap = sum(1 / w.rel for w in workers)
    span = max(j.arrival for j in jobs)
    load = sum(j.work for j in jobs) / span / cap
    assert 0.55 < load < 0.9


def test_job_order_independent_of_fleet_size_rng_streams():
    cfg = small_cfg()
    w1 = make_fleet(2, cfg, hosts())
    assert len(w1) == 4 and [w.cls for w in w1] == ["CPU", "CPU", "CUDA", "OPTIX"]


def test_bootstrap_ci_covers_known_mean():
    rng = np.random.default_rng(0)
    hit = 0
    for i in range(200):
        x = rng.normal(5.0, 2.0, 40)
        _, lo, hi = boot_ci(x, n_boot=400, seed=i)
        hit += lo <= 5.0 <= hi
    assert 0.88 <= hit / 200 <= 0.995


def test_paired_diff_ci_sign():
    rng = np.random.default_rng(1)
    b = rng.normal(0, 1, 60)
    d, lo, hi = paired_diff_ci(b + 0.5, b)
    assert d == pytest.approx(0.5) and lo > 0.4


def test_main_scheduler_names():
    assert MAIN == ["FIFO", "SJF", "DEADLINE", "COST", "FAIR"]


def _jobs(cfg, seed=4):
    w = make_fleet(seed, cfg, hosts())
    return make_jobs(seed, cfg, w, SCENES)


def test_estimate_sigma_zero_keeps_rng_stream():
    a = _jobs(small_cfg(est_sigma=0.0))
    b = _jobs(small_cfg(est_sigma=0.25))
    assert [j.work for j in a] == [j.work for j in b]
    assert [j.arrival for j in a] == [j.arrival for j in b]
    assert [j.deadline for j in a] == [j.deadline for j in b]
    assert all(np.array_equal(x.eps, y.eps) for x, y in zip(a, b))
    assert all(j.est_work == j.work for j in a)


def test_scene_deadline_mode_is_size_independent():
    a = _jobs(small_cfg(deadline_mode="size"))
    b = _jobs(small_cfg(deadline_mode="scene"))
    assert [j.work for j in a] == [j.work for j in b]
    assert [j.arrival for j in a] == [j.arrival for j in b]
    base = {}
    for j in b:
        slack = j.deadline - j.arrival - 600.0
        assert slack > 0
        base.setdefault(j.batch, []).append(slack / SCENES[j.scene])
    for r in base.values():
        assert max(r) / min(r) < 3.0
    assert any(x.deadline != y.deadline for x, y in zip(a, b))


def test_idle_billing_sensitivity_is_ordered_and_exact():
    from rendersched.metrics import summarize
    sim = Sim(3, small_cfg(), "FIFO", hosts(), SCENES).run()
    m = summarize(sim)
    assert m["cost_per_job"] < m["cost_job_idle50"] < m["cost_job_idle100"]
    mk = m["makespan"]
    full = sum(w.price_s * mk for w in sim.workers) / len(sim.jobs)
    assert m["cost_job_idle100"] == pytest.approx(full)
    assert m["cost_job_idle50"] == pytest.approx((m["cost_per_job"] + m["cost_job_idle100"]) / 2)


def test_class_costs_sum_to_total_and_busy_decomposition():
    from rendersched.metrics import summarize, CLASSES
    m = summarize(Sim(3, small_cfg(fail_mult=4.0), "COST", hosts(), SCENES).run())
    assert sum(m[f"costjob_{c}"] for c in CLASSES) == pytest.approx(m["cost_per_job"])
    assert m["busy_per_job"] * m["price_per_busy_s"] == pytest.approx(m["cost_per_job"])
