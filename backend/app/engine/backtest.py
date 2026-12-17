"""Back-test: score a past date with only what was known then, compare with what got built.

Truth = builds matched to plan lines first-in-first-out (the same rule the score uses),
counted up to the end of the horizon. Model versions are switched on one at a time, so
each parameter's effect on the error is visible.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .model import Config, run
from .outcome import allocate_builds

VERSIONS = [
    ("v0", "Believe promised dates", Config(use_history=False, censoring=False, age_conditioning=False,
                                             same_truck=False, approval_wait=False)),
    ("v1", "+ each supplier's real delay history", Config(censoring=False, age_conditioning=False,
                                                           same_truck=False, approval_wait=False)),
    ("v2", "+ count open POs as 'still late' (survival)", Config(age_conditioning=False, same_truck=False,
                                                                  approval_wait=False)),
    ("v3", "+ a PO already late is judged by its age", Config(same_truck=False, approval_wait=False)),
    ("v4", "+ approval wait and same-truck POs (final)", Config()),
]

CASES = {
    "2026-11-01": {"month": "2026-11", "horizon_end": "2026-11-30",
                   "label": "1 Nov, November plan, built by 30 Nov"},
    "2026-12-01": {"month": "2026-12", "horizon_end": "2026-12-14",
                   "label": "1 Dec, December plan lines due 1-14 Dec, built by 14 Dec (actuals stop there)"},
}


def truth(t, horizon_end) -> pd.Series:
    plan = t.production_plan[t.production_plan.plan_status == "final"]
    a = allocate_builds(plan, t.production_actuals, cutoff=pd.Timestamp(horizon_end) + pd.Timedelta(days=1))
    return a.set_index("plan_line_id").built_qty


def evaluate(t, as_of: str, cfg: Config = Config()) -> dict:
    case = CASES[as_of]
    r = run(t, as_of, case["month"], cfg=cfg, chase_gain=False, horizon_end=case["horizon_end"])
    L = r.lines[r.lines.scored].copy()
    L["actual_qty"] = L.plan_line_id.map(truth(t, case["horizon_end"])).fillna(0)
    L["actual"] = L.actual_qty / L.planned_qty
    L["actual_value"] = L.actual_qty * L.unit_price
    pv = L.planned_value.sum()
    pred, act = L.expected_value.sum() / pv, L.actual_value.sum() / pv
    L["day"] = L.build_date.dt.strftime("%Y-%m-%d")
    days = L.groupby("day").agg(planned=("planned_value", "sum"), expected=("expected_value", "sum"),
                                actual=("actual_value", "sum")).reset_index()
    bins = [-0.01, 0.1, 0.3, 0.5, 0.7, 0.9, 1.01]
    L["bin"] = pd.cut(L.readiness, bins, labels=["0-10%", "10-30%", "30-50%", "50-70%", "70-90%", "90-100%"])
    cal = L.groupby("bin", observed=True).agg(lines=("actual", "size"), predicted=("readiness", "mean"),
                                              actual=("actual", "mean")).reset_index()
    cal["bin"] = cal["bin"].astype(str)
    orders = L.groupby("so_id").agg(planned=("planned_value", "sum"), expected=("expected_value", "sum"),
                                    actual=("actual_value", "sum")).reset_index()
    return {
        "as_of": as_of, "label": case["label"], "lines": int(len(L)),
        "planned_value": float(pv), "predicted": float(pred), "actual": float(act),
        "month_error_pts": float((pred - act) * 100),
        "line_mae": float((L.readiness - L.actual).abs().mean()),
        "brier": float(((L.readiness - L.actual) ** 2).mean()),
        "order_mae": float(((orders.expected - orders.actual).abs() / orders.planned).mean()),
        "days": days.to_dict("records"), "calibration": cal.to_dict("records"),
    }


def full_report(t) -> dict:
    out = {"cases": {}, "versions": []}
    for as_of in CASES:
        out["cases"][as_of] = evaluate(t, as_of)
        for vid, label, cfg in VERSIONS:
            e = evaluate(t, as_of, cfg)
            out["versions"].append({"as_of": as_of, "version": vid, "label": label,
                                    **{k: e[k] for k in ("predicted", "actual", "month_error_pts",
                                                         "line_mae", "brier", "order_mae")}})
    return out
