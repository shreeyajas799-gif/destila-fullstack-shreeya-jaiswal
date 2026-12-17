"""Match builds to plan lines, first in first out.

A build for an order and product fills that pair's earliest unbuilt plan line,
whatever day the build happened. This is how catch-up builds (a part arrives
late, the line builds three days' worth at once) get credited.
"""
from __future__ import annotations

import pandas as pd


def allocate_builds(plan: pd.DataFrame, actuals: pd.DataFrame, cutoff: pd.Timestamp | None = None) -> pd.DataFrame:
    """Return plan with `built_qty` (and `done_date`, when the line was fully built).

    plan: plan_line_id, so_id, fg_code, build_date, planned_qty
    actuals: so_id, fg_code, build_date, built_qty. Only builds dated before `cutoff` count.
    """
    plan = plan.sort_values(["build_date", "plan_line_id"]).copy()
    plan["built_qty"] = 0.0
    plan["done_date"] = pd.NaT
    act = actuals if cutoff is None else actuals[actuals.build_date < cutoff]
    act = act.sort_values("build_date")
    idx_by_key = {k: list(g.index) for k, g in plan.groupby(["so_id", "fg_code"])}
    built = plan["built_qty"].to_dict()
    planned = plan["planned_qty"].to_dict()
    done = {}
    for (so, fg), g in act.groupby(["so_id", "fg_code"]):
        lines = idx_by_key.get((so, fg), [])
        i = 0
        for d, q in zip(g.build_date, g.built_qty):
            q = float(q)
            while q > 1e-9 and i < len(lines):
                li = lines[i]
                take = min(q, planned[li] - built[li])
                built[li] += take
                q -= take
                if planned[li] - built[li] <= 1e-9:
                    done[li] = d
                    i += 1
            # Builds beyond every plan line (none in this data) are ignored.
    plan["built_qty"] = pd.Series(built)
    plan["done_date"] = pd.Series(done, dtype="datetime64[ns]").reindex(plan.index)
    return plan
