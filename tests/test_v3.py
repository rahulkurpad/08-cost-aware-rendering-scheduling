"""Tests for this revision: starvation guard, hard budget, calibrated timing, MATCH and its solver,
and exact reproduction of the earlier revision with every new option off."""
import csv
import itertools
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "scripts"))

from rendersched.config import Config
from rendersched.metrics import run_one, summarize
from rendersched.rdb import assign_min
from rendersched.schedulers import SCHEDULERS
from rendersched.sim import Sim
from rendersched.tuned import TUNED, resolve, rdb_frozen
from rendersched.workload import Job, Worker
from test_sim import SCENES, hosts, small_cfg


def build(cfg, sched, specs, workers):
    jobs = [Job(id=i, user=s.get("user", 0), scene="a", batch=i, arrival=s["arrival"], work=s["work"],
                est_work=s.get("est", s["work"]), deadline=s.get("deadline", 1e9), lic=False,
                eps=np.zeros(len(workers))) for i, s in enumerate(specs)]
    return Sim(0, cfg.with_(fail_mult=0.0), sched, None, None, jobs=jobs, workers=workers)


def W(i, cls="CPU", rel=1.0, price=1.0):
    return Worker(idx=i, cls=cls, host=f"w{i}", rel=rel, sd=0.0, price_s=price)


# --- assignment solver ------------------------------------------------------------------------

def test_assign_min_matches_brute_force():
    rng = np.random.default_rng(1)
    for _ in range(200):
        n = int(rng.integers(1, 5))
        m = int(rng.integers(n, 7))
        C = rng.uniform(0, 10, (n, m))
        if rng.random() < 0.3:
            C[rng.random((n, m)) < 0.3] = 1e9
        got = assign_min(C)
        assert len(set(got.tolist())) == n and all(0 <= c < m for c in got)
        best = min(sum(C[i, p[i]] for i in range(n)) for p in itertools.permutations(range(m), n))
        assert sum(C[i, got[i]] for i in range(n)) == pytest.approx(best)


def test_match_registered_and_runs():
    sim = Sim(3, small_cfg(), "MATCH", hosts(), SCENES).run()
    assert all(j.finish is not None for j in sim.jobs)


def test_match_does_not_send_two_jobs_to_one_busy_worker():
    # one cheap busy worker, one dear idle worker: only one job can hold the busy worker's slot
    cfg = Config(rdb_lambda0=1.0, rdb_kappa=0.0, rdb_k_factor=2.0)
    ws = [W(0, rel=1.0, price=1.0), W(1, rel=1.0, price=3.0)]
    specs = [dict(arrival=0, work=100, deadline=1e6), dict(arrival=1, work=10, deadline=1e6),
             dict(arrival=1, work=10, deadline=1e6)]
    sim = build(cfg, "MATCH", specs, ws)
    # occupy the cheap worker before the other two arrive: start job 0 there by hand
    sim.queue.append(sim.jobs[0])
    sim.start(sim.jobs[0], ws[0], 0.0)
    sim.queue += [sim.jobs[1], sim.jobs[2]]
    sim.now = 1.0
    sim.sched.assign(sim, 1.0, [ws[1]])
    assert ws[1].job is not None


# --- defaults reproduce the earlier revision ----------------------------------------------------

def _row(sweep, sched, seed):
    with open(ROOT / "results" / "raw" / "runs.csv") as f:
        for r in csv.DictReader(f):
            if r["sweep"] == sweep and r["sched"] == sched and r["seed"] == str(seed) and r["value"] == "base":
                return r
    raise KeyError


@pytest.mark.parametrize("sched", ["RDB", "DEADLINE", "EDF-COST"])
def test_new_options_off_reproduce_committed_heldout_rows(sched):
    cfg = Config().with_(**rdb_frozen())
    r = run_one(10000, cfg, sched)
    old = _row("heldout", sched, 10000)
    for k in ("cost_per_job", "deadline_ok", "p99_wait", "max_wait", "util_up_arr", "spend_ratio"):
        assert r[k] == pytest.approx(float(old[k]), rel=1e-12, abs=1e-12)


def test_rdb_sg_with_infinite_parameters_equals_rdb():
    cfg = small_cfg()
    a = summarize(Sim(4, cfg, "RDB", hosts(), SCENES).run())
    b = summarize(Sim(4, cfg, "RDB-SG", hosts(), SCENES).run())
    for k in ("cost_per_job", "deadline_ok", "p99_wait", "max_wait"):
        assert a[k] == b[k]


def test_calibration_aware_planner_equals_plain_without_calibration():
    cfg = small_cfg(rdb_age_s=7200.0, rdb_guard_s=36000.0)
    a = summarize(Sim(4, cfg, "RDB-SG", hosts(), SCENES).run())
    b = summarize(Sim(4, cfg, "RDB-SG-Cal", hosts(), SCENES).run())
    assert a["cost_per_job"] == b["cost_per_job"] and a["p99_wait"] == b["p99_wait"]


# --- starvation guard ---------------------------------------------------------------------------

def test_aging_gives_a_late_job_a_fallback_deadline_ahead_of_far_deadlines():
    # one worker; job 1 is already late, job 2 has a far deadline. RDB puts the late job last;
    # RDB-SG with a 1-hour wait target gives it a fallback deadline before job 2's.
    cfg = Config(rdb_lambda0=1.0, rdb_kappa=0.0, rdb_age_s=3600.0)
    specs = [dict(arrival=0, work=100, deadline=1e6), dict(arrival=1, work=50, deadline=10),
             dict(arrival=2, work=50, deadline=1e5)]
    rdb = build(cfg, "RDB", specs, [W(0)]).run()
    sg = build(cfg, "RDB-SG", specs, [W(0)]).run()
    assert rdb.jobs[2].finish < rdb.jobs[1].finish
    assert sg.jobs[1].finish < sg.jobs[2].finish
    assert all(j.finish <= j.deadline for j in (sg.jobs[0], sg.jobs[2]))


def test_wait_target_stops_deferral_of_a_loose_deadline_job():
    # cheap worker busy until 1000 s; a loose-deadline job would wait for it under RDB, but its
    # planning deadline under RDB-SG is a + A + fastest runtime = 151 s, so it takes the dear idle worker
    cfg = Config(rdb_lambda0=1000.0, rdb_kappa=0.0, rdb_age_s=100.0)
    ws = lambda: [W(0, rel=1.0, price=1.0), W(1, rel=0.5, price=4.0)]
    specs = [dict(arrival=0, work=1000, deadline=1e6), dict(arrival=1, work=100, deadline=1e6)]
    rdb = build(cfg, "RDB", specs, ws()).run()
    sg = build(cfg, "RDB-SG", specs, ws()).run()
    assert rdb.jobs[1].finish == pytest.approx(1100.0)
    assert sg.jobs[1].finish == pytest.approx(51.0)


def test_hard_guard_protects_an_old_job_against_a_newer_deadline():
    cfg = Config(rdb_lambda0=1.0, rdb_kappa=0.0, rdb_guard_s=50.0)
    specs = [dict(arrival=0, work=100, deadline=1e6), dict(arrival=1, work=10, deadline=1e6),
             dict(arrival=90, work=10, deadline=150)]
    sg = build(cfg, "RDB-SG", specs, [W(0)]).run()
    # at t=100 job 1 has waited 99 s > 50 s and is protected, so it runs before job 2
    assert sg.jobs[1].finish < sg.jobs[2].finish
    rdb = build(cfg, "RDB", specs, [W(0)]).run()
    assert rdb.jobs[2].finish < rdb.jobs[1].finish


def test_guard_lowers_max_wait_on_a_loaded_run():
    cfg = small_cfg(n_jobs=300, load=1.0)
    a = summarize(Sim(2, cfg, "RDB", hosts(), SCENES).run())
    b = summarize(Sim(2, cfg.with_(rdb_age_s=3600.0, rdb_guard_s=4 * 3600.0), "RDB-SG", hosts(), SCENES).run())
    assert b["max_wait"] <= a["max_wait"]


# --- hard budget ------------------------------------------------------------------------------

def test_budget_off_metrics_are_nan_and_nothing_rejected():
    m = summarize(Sim(3, small_cfg(), "FIFO", hosts(), SCENES).run())
    assert m["reject_frac"] == 0 and math.isnan(m["cap_ratio"])


@pytest.mark.parametrize("pol", ["reject", "delay", "degrade"])
@pytest.mark.parametrize("sched", ["DEADLINE", "RDB", "EDF-COST", "RDB-SG", "MATCH"])
def test_budget_every_job_resolved_and_cap_respected_with_exact_estimates(pol, sched):
    # exact estimates and no runtime noise: billed cost can never exceed the cap
    cfg = small_cfg(budget_beta=1.2, budget_policy=pol, est_sigma=0.0, fail_mult=0.0, rdb_age_s=7200.0)
    hs = [dict(h, sd=0.0) for h in hosts()]
    sim = Sim(5, cfg.with_(homog=False), sched, hs, SCENES)
    for w in sim.workers:
        w.sd = 0.0
    for j in sim.jobs:
        j.eps = np.zeros(len(sim.workers))
        j.est_work = j.work
    sim.run()
    assert all((j.finish is not None) != j.rejected for j in sim.jobs)
    assert sim.max_over <= 1e-9
    m = summarize(sim)
    assert m["cap_ratio"] <= 1.0 + 1e-9


def test_budget_binds_reject_rejects_and_degrade_waits():
    base = small_cfg(n_jobs=300, load=0.95)
    free = summarize(Sim(6, base, "DEADLINE", hosts(), SCENES).run())
    rej = summarize(Sim(6, base.with_(budget_beta=1.1, budget_policy="reject"), "DEADLINE", hosts(), SCENES).run())
    deg = summarize(Sim(6, base.with_(budget_beta=1.1, budget_policy="degrade"), "DEADLINE", hosts(), SCENES).run())
    assert rej["reject_frac"] > 0.01
    assert deg["reject_frac"] <= rej["reject_frac"]
    assert rej["cost"] < free["cost"] and deg["cost"] < free["cost"]


def test_budget_admission_rejects_when_reserve_is_full():
    # one worker, beta = 1: the 10% margin makes the first job's admission fail (1.1c > c); its
    # allowance stays in the period budget, so the second job (cap 2c, need 1.1c) is admitted
    cfg = Config(budget_beta=1.0, budget_policy="reject")
    sim = build(cfg, "FIFO", [dict(arrival=0, work=10), dict(arrival=0, work=10)], [W(0)]).run()
    assert [j.rejected for j in sim.jobs] == [True, False]
    cfg = Config(budget_beta=1.25, budget_policy="reject")
    sim = build(cfg, "FIFO", [dict(arrival=0, work=10), dict(arrival=0, work=10)], [W(0)]).run()
    assert sum(j.rejected for j in sim.jobs) == 0 and sim.jobs[1].finish == 20.0


def test_budget_delay_admits_a_held_job_once_headroom_appears():
    # beta = 1.05 < 1 + margin: job 0 is held at arrival; jobs 1 and 2 are admitted with the budget
    # job 0 brought; once both have run at their estimate, the unused margin admits job 0
    cfg = Config(budget_beta=1.05, budget_policy="delay")
    specs = [dict(arrival=0, work=10), dict(arrival=0, work=10), dict(arrival=0, work=10)]
    sim = build(cfg, "FIFO", specs, [W(0)]).run()
    assert sim.jobs[0].deferred and not sim.jobs[0].rejected
    assert sim.jobs[0].finish == pytest.approx(30.0)
    assert not any(j.rejected for j in sim.jobs)


def test_budget_degrade_falls_back_to_cheapest_affordable_worker():
    cfg = Config(budget_beta=1.25, budget_policy="degrade")
    ws = [W(0, rel=1.0, price=1.0), W(1, rel=0.5, price=4.0)]
    sim = build(cfg, "DEADLINE", [dict(arrival=0, work=10), dict(arrival=0, work=10)], ws).run()
    assert ws[1].busy_time == 0
    assert sim.jobs[0].finish == 10.0 and sim.jobs[1].finish == 20.0


def test_infeasibility_flags():
    cfg = Config(budget_beta=1.25)
    ws = [W(0, rel=1.0, price=1.0), W(1, rel=0.1, price=50.0)]
    sim = build(cfg, "DEADLINE", [dict(arrival=0, work=100, deadline=50), dict(arrival=0, work=100, deadline=5)], ws).run()
    a, b = sim.jobs
    assert not a.dl_infeasible and a.bud_infeasible
    assert b.dl_infeasible and b.bud_infeasible


# --- calibrated timing --------------------------------------------------------------------------

def test_overhead_adds_fixed_seconds_per_attempt():
    cfg = Config(overhead_cpu_s=5.0, overhead_gpu_s=9.0)
    sim = build(cfg, "FIFO", [dict(arrival=0, work=10), dict(arrival=0, work=10)], [W(0), W(1, cls="CUDA")]).run()
    assert sorted(j.finish for j in sim.jobs) == [15.0, 19.0]


def test_interference_slows_partners_while_both_are_busy():
    cfg = Config(cohost=True, interf_cpu=1.5, interf_gpu=1.2)
    ws = [W(0), W(1, cls="CUDA")]
    sim = build(cfg, "FIFO", [dict(arrival=0, work=30), dict(arrival=0, work=12)], ws).run()
    # both busy from 0: GPU job runs at 1/1.2 speed and needs 12 s solo -> ends at 14.4;
    # CPU job has done 14.4/1.5 = 9.6 solo seconds by then, the rest at full speed -> 14.4 + 20.4
    gpu, cpu = sim.jobs[1].finish, sim.jobs[0].finish
    assert gpu == pytest.approx(14.4)
    assert cpu == pytest.approx(14.4 + (30 - 9.6))


def test_interference_off_without_cohost():
    cfg = Config(cohost=False, interf_cpu=1.5, interf_gpu=1.2)
    sim = build(cfg, "FIFO", [dict(arrival=0, work=30), dict(arrival=0, work=12)], [W(0), W(1, cls="CUDA")]).run()
    assert [j.finish for j in sim.jobs] == [30.0, 12.0]


def test_cal_aware_planner_includes_overhead():
    cfg = Config(overhead_cpu_s=5.0, rdb_age_s=1e9)
    sim = build(cfg, "RDB-SG-Cal", [dict(arrival=0, work=10)], [W(0)])
    assert sim.sched._rt(sim, sim.jobs[0], sim.workers[0]) == pytest.approx(15.0)
    sim2 = build(cfg, "RDB-SG", [dict(arrival=0, work=10)], [W(0)])
    assert sim2.sched._rt(sim2, sim2.jobs[0], sim2.workers[0]) == pytest.approx(10.0)


# --- tuned names and calibration file -----------------------------------------------------------

def test_resolve_applies_tuned_parameters():
    fz = {"RDB-SG": dict(rdb_age_s=7200.0, rdb_guard_s=math.inf, rdb_lambda0=4.0),
          "EDF-COST": dict(cost_tau=2.0, cost_theta=0.5), "COST": dict(cost_tau=1.1, cost_theta=3.0),
          "MATCH": dict(rdb_lambda0=8.0, rdb_kappa=0.0, rdb_k_factor=2.0)}
    s, c = resolve("EDF-COST-T", Config(), fz)
    assert s == "EDF-COST" and c.cost_tau == 2.0 and c.cost_theta == 0.5
    s, c = resolve("RDB-SG-Cal-T", Config(), fz)
    assert s == "RDB-SG-Cal" and c.rdb_age_s == 7200.0 and c.rdb_lambda0 == 4.0
    s, c = resolve("DEADLINE", Config(), fz)
    assert s == "DEADLINE" and c == Config()
    assert set(TUNED) >= {"RDB-SG-T", "EDF-COST-T", "COST-T", "MATCH-T"}


def test_calibration_uses_only_the_calibration_renders():
    import calibrate
    cal = calibrate.fit(calibrate.load())
    assert cal["n_renders"] == 54
    assert cal["source"] == "results/real_renders/renders.csv"
    stored = json.load(open(ROOT / "results" / "calibration" / "calibration.json"))
    assert stored["overhead_cpu_s"] == pytest.approx(cal["overhead_cpu_s"])
    assert stored["interf_cpu"] == pytest.approx(cal["interf_cpu"])
    assert 1.0 < cal["interf_cpu"] < 2.0 and cal["overhead_gpu_s"] > 0
