"""Tests on the score maths. They use small hand-made inputs, so they run without the data."""
import numpy as np
import pandas as pd
import pytest

from app.engine.model import Unit, simulate_order
from app.engine.outcome import allocate_builds
from app.engine.supplier import GRID, km_cdf, naive_cdf, sample_approval_wait
from app.views import kpis, status_of

N = 200


def lines(*rows):
    """rows: (plan_line_id, fg_code, due_day, remaining)"""
    return pd.DataFrame(rows, columns=["plan_line_id", "fg_code", "due_day", "remaining"]).assign(scored=True)


BOM = {"FG": {"A": 1, "B": 2}}


def unit(rm, qty, day):
    return Unit(f"u:{rm}:{day}", "SO", rm, qty, "po_open", arrivals=np.full(N, float(day)))


# ---------------------------------------------------------------- the build simulation

def test_enough_stock_means_fully_ready():
    out = simulate_order(lines(("L1", "FG", 3, 100)), BOM, {"A": 100, "B": 200}, [], N, end_day=10)
    f_end, f_due, _ = out[0]
    assert f_end.mean() == 1 and f_due.mean() == 1


def test_scarcest_part_sets_the_share():
    # B needs 2 per unit: 100 of B covers 50 of 100 units.
    out = simulate_order(lines(("L1", "FG", 3, 100)), BOM, {"A": 100, "B": 100}, [], N, end_day=10)
    assert out[0][0].mean() == pytest.approx(0.5)


def test_earlier_line_consumes_parts_first():
    L = lines(("L1", "FG", 1, 60), ("L2", "FG", 2, 60))
    out = simulate_order(L, BOM, {"A": 100, "B": 200}, [], N, end_day=10)
    assert out[0][0].mean() == 1
    assert out[1][0].mean() == pytest.approx(40 / 60)


def test_part_arriving_after_due_day_but_before_month_end():
    L = lines(("L1", "FG", 2, 100))
    out = simulate_order(L, BOM, {"A": 100}, [unit("B", 200, 5)], N, end_day=10)
    f_end, f_due, _ = out[0]
    assert f_due.mean() == 0          # not there on the day
    assert f_end.mean() == 1          # but built by month end (catch-up)


def test_part_arriving_after_month_end_counts_zero():
    out = simulate_order(lines(("L1", "FG", 2, 100)), BOM, {"A": 100}, [unit("B", 200, 40)], N, end_day=10)
    assert out[0][0].mean() == 0


def test_uncertain_arrival_gives_its_probability():
    u = Unit("u", "SO", "B", 200, "po_open", arrivals=np.where(np.arange(N) < N * 0.3, 3.0, 50.0))
    out = simulate_order(lines(("L1", "FG", 2, 100)), BOM, {"A": 100}, [u], N, end_day=10)
    assert out[0][0].mean() == pytest.approx(0.3)


def test_random_rejections_reduce_usable_qty():
    u = Unit("u", "SO", "B", 200, "po_open", arrivals=np.zeros(N), qty_sims=np.full(N, 100.0))
    out = simulate_order(lines(("L1", "FG", 2, 100)), BOM, {"A": 100}, [u], N, end_day=10)
    assert out[0][0].mean() == pytest.approx(0.5)


def test_month_already_over_builds_nothing_more():
    out = simulate_order(lines(("L1", "FG", 0, 100)), BOM, {"A": 100, "B": 200}, [], N, end_day=-1)
    assert out[0][0].mean() == 0


# ---------------------------------------------------------------- matching builds to plan lines

def test_builds_fill_earliest_plan_line_first():
    plan = pd.DataFrame({"plan_line_id": ["P1", "P2", "P3"], "so_id": "S", "fg_code": "F",
                         "build_date": pd.to_datetime(["2026-11-01", "2026-11-02", "2026-11-03"]),
                         "planned_qty": [100, 100, 100]})
    act = pd.DataFrame({"so_id": "S", "fg_code": "F", "build_date": pd.to_datetime(["2026-11-05", "2026-11-06"]),
                        "built_qty": [150, 30]})
    a = allocate_builds(plan, act).set_index("plan_line_id")
    assert list(a.built_qty) == [100, 80, 0]
    assert a.loc["P1", "done_date"] == pd.Timestamp("2026-11-05")
    a2 = allocate_builds(plan, act, cutoff=pd.Timestamp("2026-11-06")).set_index("plan_line_id")
    assert list(a2.built_qty) == [100, 50, 0]      # the 6 Nov build is not known yet


def test_identical_build_rows_are_both_counted():
    plan = pd.DataFrame({"plan_line_id": ["P1", "P2"], "so_id": "S", "fg_code": "F",
                         "build_date": pd.to_datetime(["2026-11-01", "2026-11-02"]), "planned_qty": [50, 50]})
    act = pd.DataFrame({"so_id": "S", "fg_code": "F", "build_date": pd.to_datetime(["2026-11-02"] * 2),
                        "built_qty": [50, 50]})
    assert allocate_builds(plan, act).built_qty.sum() == 100


# ---------------------------------------------------------------- supplier delay curves

def test_km_without_censoring_equals_plain_share():
    t = np.array([0, 5, 5, 10]); w = np.ones(4)
    assert np.allclose(km_cdf(t, w, np.ones(4, bool)), naive_cdf(t, w))


def test_censored_open_pos_make_suppliers_look_later():
    t = np.array([2, 3, 4, 20, 20]); w = np.ones(5)
    ev = np.array([1, 1, 1, 0, 0], bool)
    km, naive = km_cdf(t, w, ev), naive_cdf(t[ev], w[ev])
    at10 = list(GRID).index(10)
    assert naive[at10] == 1.0
    assert km[at10] == pytest.approx(0.6)       # 2 of 5 are still out after 20 days


def test_approval_wait_is_conditional_on_time_waited():
    hist = np.sort(np.r_[np.full(80, 0.5), np.linspace(2, 30, 20)])
    u = np.random.default_rng(0).random(2000)
    fresh = sample_approval_wait(hist, 0.0, u).mean()
    stuck = sample_approval_wait(hist, 5.0, u).mean()
    assert stuck > fresh                           # a PO already waiting 5 days is a slow one
    assert (sample_approval_wait(hist, 5.0, u) >= 0).all()


# ---------------------------------------------------------------- totals agree

def test_month_score_is_value_weighted_sum_of_lines():
    L = pd.DataFrame({"planned_value": [100.0, 300.0], "expected_value": [50.0, 300.0], "built_value": [0, 0],
                      "planned_qty": [1, 3], "expected_qty": [0.5, 3], "built_qty": [0, 0],
                      "remaining": [1, 3], "readiness": [0.5, 1.0]})
    k = kpis(L)
    assert k["score"] == pytest.approx(350 / 400)
    assert k["value_at_risk"] == pytest.approx(50)


def test_status_words():
    assert status_of(0.95, False) == "On track"
    assert status_of(0.6, False) == "At risk"
    assert status_of(0.2, False) == "Unlikely"
    assert status_of(0.2, True) == "Built"
