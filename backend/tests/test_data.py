"""Checks on the real data pack (skipped when data/ is not present)."""
import pandas as pd
import pytest

from app.db import DATA_DIR
from app.load import clean, read_raw

pytestmark = pytest.mark.skipif(not (DATA_DIR / "tables").exists(), reason="data pack not present")


@pytest.fixture(scope="module")
def cleaned():
    return clean(read_raw())


def test_duplicate_po_lines_removed(cleaned):
    t, issues = cleaned
    assert not t["purchase_order_lines"].po_line_id.duplicated().any()
    assert "Exact duplicate PO lines" in " ".join(issues.issue)


def test_identical_build_rows_kept(cleaned):
    t, _ = cleaned
    assert len(t["production_actuals"]) == 325


def test_every_issue_says_how_it_was_handled(cleaned):
    _, issues = cleaned
    assert issues.how_handled.str.len().min() > 20


def test_engine_totals_agree_on_real_data(cleaned):
    from app.engine.data import prepare
    from app.engine.model import Config, run
    from app import views
    t = prepare({k: v for k, v in cleaned[0].items() if k != "value_chain_inbox"})
    r = run(t, "2026-12-15", "2026-12", Config(n_sims=100), chase_gain=False)
    s = views.summary(t, r, views.Names(t))
    total = s["kpi"]["expected_value"]
    assert sum(d["expected_value"] for d in s["days"]) == pytest.approx(total)
    assert sum(o["expected_value"] for o in s["orders"]) == pytest.approx(total)
    assert sum(p["expected_value"] for p in s["products"]) == pytest.approx(total)
    assert all(0 <= l["readiness"] <= 1 + 1e-9 for l in s["lines"])
    assert sum(s["split"].values()) == pytest.approx(s["kpi"]["planned_value"])   # tiles add up to the plan
    assert s["kpi"]["lines_built"] + s["kpi"]["lines_on_track"] + s["kpi"]["lines_at_risk"] + \
           s["kpi"]["lines_unlikely"] == s["kpi"]["lines"]


def test_backtest_uses_only_past_data(cleaned):
    """Changing anything dated after the as-of date must not change the 1 Nov score."""
    from app.engine.data import prepare
    from app.engine.model import Config, run
    raw = {k: v for k, v in cleaned[0].items() if k != "value_chain_inbox"}
    base = run(prepare(raw), "2026-11-01", "2026-11", Config(n_sims=100), chase_gain=False)
    raw2 = {k: v.copy() for k, v in raw.items()}
    late = raw2["receipts"].grn_date >= "2026-11-01"
    raw2["receipts"] = raw2["receipts"][~late]                       # drop all future receipts
    raw2["production_actuals"] = raw2["production_actuals"][raw2["production_actuals"].build_date < "2026-11-01"]
    after = run(prepare(raw2), "2026-11-01", "2026-11", Config(n_sims=100), chase_gain=False)
    a = base.lines[base.lines.scored].expected_value.sum()
    b = after.lines[after.lines.scored].expected_value.sum()
    assert a == pytest.approx(b)
