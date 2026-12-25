import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from rendersched.config import Config
from rendersched.metrics import summarize
from rendersched.rdb import RDB, VARIANTS, lease_cost_seconds, lease_extra
from rendersched.schedulers import SCHEDULERS
from rendersched.sim import Sim
from test_sim import SCENES, hosts, manual, small_cfg


# --- billing windows ------------------------------------------------------------------------

def test_lease_single_span_rounds_up():
    assert lease_cost_seconds([(0, 10)], 60) == 60
    assert lease_cost_seconds([(0, 60)], 60) == 60
    assert lease_cost_seconds([(0, 61)], 60) == 120


def test_lease_spans_inside_open_lease_are_free():
    assert lease_cost_seconds([(0, 10), (20, 50)], 60) == 60


def test_lease_extends_from_its_own_start():
    # lease opened at 5 covers [5, 65); a span to 70 extends it to [5, 125)
    assert lease_cost_seconds([(5, 30), (40, 70)], 60) == 120


def test_lease_closes_and_reopens_after_gap():
    assert lease_cost_seconds([(0, 10), (100, 110)], 60) == 120


def test_lease_order_independent_and_at_least_busy():
    rng = np.random.default_rng(0)
    for _ in range(50):
        s = np.sort(rng.uniform(0, 1000, 8))
        spans, t = [], 0.0
        for x in s:
            a = max(t, x)
            b = a + rng.uniform(1, 80)
            spans.append((a, b))
            t = b
        busy = sum(b - a for a, b in spans)
        tot = lease_cost_seconds(spans, 60)
        assert tot >= busy - 1e-9
        assert tot == lease_cost_seconds(list(reversed(spans)), 60)
        assert tot % 60 == pytest.approx(0) or tot % 60 == pytest.approx(60)


def test_lease_extra_matches_lease_cost_difference():
    spans = [(0, 30), (35, 50)]
    W = 60
    st = None
    for a, b in spans:
        if st is None or a >= st[1]:
            st = (a, a + math.ceil((b - a) / W) * W)
        elif b > st[1]:
            st = (st[0], st[0] + math.ceil((b - st[0]) / W) * W)
    for s, e in [(55, 58), (55, 70), (200, 210), (60, 130)]:
        extra = lease_extra(None, s, e, W, st)
        assert extra == pytest.approx(lease_cost_seconds(spans + [(s, e)], W) - lease_cost_seconds(spans, W))


def test_lease_metric_in_summary_is_consistent():
    sim = Sim(3, small_cfg(lease_s=900.0), "FIFO", hosts(), SCENES).run()
    m = summarize(sim)
    direct = sum(w.price_s * lease_cost_seconds(w.spans, 900.0) for w in sim.workers) / len(sim.jobs)
    assert m["cost_job_lease"] == pytest.approx(direct)
    assert m["cost_job_lease"] >= m["cost_per_job"] - 1e-12
    assert 0 < m["lease_busy_frac"] <= 1.0


def test_lease_billing_tends_to_busy_billing_for_tiny_windows():
    sim = Sim(3, small_cfg(lease_s=1e-3), "FIFO", hosts(), SCENES).run()
    m = summarize(sim)
    assert m["cost_job_lease"] == pytest.approx(m["cost_per_job"], rel=1e-3)


# --- RDB behaviour on hand-built cases --------------------------------------------------------

def test_rdb_registered_with_all_variants():
    for n in VARIANTS:
        assert n in SCHEDULERS
        assert isinstance(SCHEDULERS[n](), RDB)


def test_rdb_waits_for_cheaper_busy_worker_when_slack_allows():
    # worker 0 cheap and slow, worker 1 expensive and fast; two long jobs with loose deadlines
    cfg = Config(rdb_lambda0=1.0, rdb_kappa=0.0)
    specs = [dict(arrival=0, work=100, deadline=1e6), dict(arrival=1, work=100, deadline=1e6)]
    sim = manual(cfg, "RDB", specs, rels=(1.0, 0.5), prices=(1.0, 4.0))
    assert sim.workers[1].busy_time == 0
    assert sorted(j.finish for j in sim.jobs) == [100.0, 200.0]


def test_rdb_uses_fast_worker_when_deadline_is_tight():
    cfg = Config(rdb_lambda0=1000.0, rdb_kappa=0.0)
    specs = [dict(arrival=0, work=100, deadline=1e6), dict(arrival=1, work=100, deadline=160)]
    sim = manual(cfg, "RDB", specs, rels=(1.0, 0.5), prices=(1.0, 4.0))
    assert sim.jobs[1].finish == pytest.approx(51.0)


def test_rdb_reservation_stops_second_deferral_to_same_worker():
    # two tight-ish jobs both prefer the cheap busy worker; with reservations the second one sees
    # the first one's reservation and takes the fast worker instead
    cfg = Config(rdb_lambda0=50.0, rdb_kappa=0.0)
    specs = [dict(arrival=0, work=100, deadline=1e6), dict(arrival=1, work=10, deadline=150),
             dict(arrival=1, work=10, deadline=150.5)]
    with_res = manual(cfg, "RDB", specs, rels=(1.0, 0.5), prices=(1.0, 40.0))
    no_res = manual(cfg, "RDB-noRes", specs, rels=(1.0, 0.5), prices=(1.0, 40.0))
    late = lambda s: sum(j.finish > j.deadline for j in s.jobs)
    assert late(with_res) == 0
    assert late(no_res) >= late(with_res)


def test_rdb_always_on_never_waits_for_a_cheaper_worker():
    cfg = Config(rdb_lambda0=1.0, rdb_kappa=0.0)
    specs = [dict(arrival=0, work=100, deadline=1e6), dict(arrival=1, work=100, deadline=1e6)]
    sim = manual(cfg, "RDB-A", specs, rels=(1.0, 0.5), prices=(1.0, 4.0))
    assert sim.workers[1].busy_time > 0
    assert sim.workers[0].busy_time > 0 and max(j.finish for j in sim.jobs) == pytest.approx(101.0)


def test_rdb_lost_cause_takes_cheapest_idle_worker():
    cfg = Config(rdb_lambda0=1.0, rdb_kappa=0.0)
    specs = [dict(arrival=0, work=100, deadline=1.0)]
    sim = manual(cfg, "RDB", specs, rels=(1.0, 0.5), prices=(1.0, 4.0))
    assert sim.workers[0].busy_time > 0 and sim.workers[1].busy_time == 0


def test_rdb_respects_license_seats():
    cfg = Config(license_seats=1, rdb_kappa=0.0)
    specs = [dict(arrival=0, work=10, lic=True), dict(arrival=0, work=10, lic=True)]
    sim = manual(cfg, "RDB", specs, rels=(1.0, 1.0))
    assert sorted(j.finish for j in sim.jobs) == [10.0, 20.0]
    assert sim.max_seats_used == 1


def test_controller_raises_lambda_when_under_budget():
    cfg = small_cfg(rdb_budget_ratio=5.0, rdb_kappa=0.5, rdb_lambda0=1.0)
    sim = Sim(3, cfg, "RDB", hosts(), SCENES).run()
    assert sim.sched.lam > 1.0
    cfg = small_cfg(rdb_budget_ratio=0.2, rdb_kappa=0.5, rdb_lambda0=1.0)
    sim = Sim(3, cfg, "RDB", hosts(), SCENES).run()
    assert sim.sched.lam < 1.0


def test_fixed_lambda_variant_keeps_lambda():
    cfg = small_cfg(rdb_kappa=0.5, rdb_lambda0=3.0)
    sim = Sim(3, cfg, "RDB-fixLam", hosts(), SCENES).run()
    assert sim.sched.lam == 3.0


def test_online_sigma_tracks_estimate_error():
    sim = Sim(3, small_cfg(est_sigma=1.0, n_jobs=400), "RDB", hosts(), SCENES).run()
    assert sim.sched.sigma(sim.cfg) > 0.5
    sim = Sim(3, small_cfg(est_sigma=0.0, n_jobs=400), "RDB", hosts(), SCENES).run()
    assert sim.sched.sigma(sim.cfg) < 0.25


@pytest.mark.parametrize("name", list(VARIANTS))
def test_rdb_variants_finish_with_consistent_accounting(name):
    cfg = small_cfg(fail_mult=2.0)
    sim = Sim(3, cfg, name, hosts(), SCENES).run()
    assert all(j.finish is not None for j in sim.jobs)
    assert sum(w.cost for w in sim.workers) == pytest.approx(sum(j.cost for j in sim.jobs))
    assert sim.seats_free == cfg.license_seats
    a = Sim(3, cfg, name, hosts(), SCENES).run()
    assert [j.finish for j in a.jobs] == [j.finish for j in sim.jobs]
