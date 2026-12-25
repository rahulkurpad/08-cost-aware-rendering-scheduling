import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from rendersched.analytic import erlang_c, mg1_fifo_wq, mg1_sjf_wq, mgc_fifo_wq_approx
from rendersched.config import Config
from rendersched.metrics import overlap, summarize
from rendersched.schedulers import ALIAS_OF, EXTRA_GRID, GRID, SCHEDULERS
from rendersched.sim import Sim
from test_sim import SCENES, hosts


def test_pk_exponential_matches_mm1():
    rng = np.random.default_rng(1)
    s = rng.exponential(1.0, 400000)
    lam = 0.5
    assert mg1_fifo_wq(lam, s) == pytest.approx(0.5 / 0.5, rel=0.02)  # rho/(mu-lam) = 1


def test_sjf_formula_equals_fifo_for_constant_sizes():
    s = np.full(1000, 2.0)
    assert mg1_sjf_wq(0.25, s) == pytest.approx(mg1_fifo_wq(0.25, s), rel=0.01)


def test_sjf_formula_beats_fifo_for_variable_sizes():
    s = np.random.default_rng(2).lognormal(0, 1, 5000)
    assert mg1_sjf_wq(0.5 / s.mean(), s) < mg1_fifo_wq(0.5 / s.mean(), s)


def test_erlang_c_known_value_and_mgc_reduces_to_mmc():
    assert erlang_c(1, 0.5) == pytest.approx(0.5)
    s = np.random.default_rng(3).exponential(1.0, 200000)
    a = 0.6
    assert mgc_fifo_wq_approx(a / s.mean(), s, 1) == pytest.approx(a / (1 - a) * s.mean(), rel=0.03)


def _homog_sim(sched, n=4000, c=1, rho=0.5, seed=0):
    cfg = Config(n_jobs=n, load=rho, fleet=(("CPU", c),), homog=True, batch_mean=1.0, license_frac=0.0,
                 fail_mult=0.0, est_sigma=0.0)
    sim = Sim(seed, cfg, sched, hosts(), SCENES).run()
    return sim


def test_simulator_matches_pollaczek_khinchine():
    ratios = []
    for seed in range(8):
        sim = _homog_sim("FIFO", seed=seed)
        s = np.array([j.work for j in sim.jobs])
        arr = np.array([j.arrival for j in sim.jobs])
        lam = (len(s) - 1) / (arr.max() - arr.min())
        wait = np.mean([j.finish - j.arrival - j.final_service for j in sim.jobs])
        ratios.append(wait / mg1_fifo_wq(lam, s))
    assert abs(np.mean(ratios) - 1.0) < 0.10


def test_simulator_matches_cobham_sjf():
    ratios = []
    for seed in range(8):
        sim = _homog_sim("SJF", seed=seed, rho=0.7)
        s = np.array([j.work for j in sim.jobs])
        arr = np.array([j.arrival for j in sim.jobs])
        lam = (len(s) - 1) / (arr.max() - arr.min())
        wait = np.mean([j.finish - j.arrival - j.final_service for j in sim.jobs])
        ratios.append(wait / mg1_sjf_wq(lam, s))
    assert abs(np.mean(ratios) - 1.0) < 0.10


def test_homogeneous_fleet_makes_all_machine_rules_identical():
    base = [j.finish for j in _homog_sim("FIFO", n=300, c=3).jobs]
    for name in ("COSTGREEDY", "COST"):
        assert [j.finish for j in _homog_sim(name, n=300, c=3).jobs] == base
    assert [j.finish for j in _homog_sim("SJF-COST", n=300, c=3).jobs] == [j.finish for j in _homog_sim("SJF", n=300, c=3).jobs]


def test_grid_has_twelve_cells_and_extras_are_registered():
    assert len(GRID) == 12 and len(EXTRA_GRID) == 6
    assert all(g in SCHEDULERS or ALIAS_OF[g] in SCHEDULERS for g in GRID)


def test_overlap_clips_intervals():
    assert overlap([(0, 5), (8, 12)], 3, 10) == pytest.approx(4.0)


def test_utilization_and_policy_fairness_metrics_are_consistent():
    sim = _homog_sim("FIFO", n=400, c=2, rho=0.6)
    m = summarize(sim)
    assert 0.0 < m["util_up_arr"] <= 1.0 + 1e-9
    assert m["util_up_all"] <= 1.0 + 1e-9
    assert m["cost_job_win50"] >= m["cost_per_job"] and m["cost_job_win100"] >= m["cost_job_win50"]
    assert m["under_wait"] >= 0 and m["over_wait"] >= 0 and np.isfinite(m["iso_ratio"])
