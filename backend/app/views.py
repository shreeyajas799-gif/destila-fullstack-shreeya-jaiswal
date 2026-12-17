"""Turn a model Run into JSON the screens use. Every total is a sum of the same line numbers,
so the month, day, order and product views always agree."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .engine.data import Tables
from .engine.model import Run, unit_view


def status_of(readiness: float, built_all: bool) -> str:
    if built_all:
        return "Built"
    if readiness >= 0.9:
        return "On track"
    if readiness >= 0.5:
        return "At risk"
    return "Unlikely"


def statusish(readiness: float) -> str:
    return "On track" if readiness >= 0.9 else "At risk" if readiness >= 0.5 else "Unlikely"


def _clean(v):
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(v) else float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else str(v.date())
    return v


def records(df: pd.DataFrame) -> list[dict]:
    return [{k: _clean(v) for k, v in row.items()} for row in df.to_dict("records")]


class Names:
    def __init__(self, t: Tables):
        self.product = t.products.set_index("product_code")["name"].to_dict()
        self.vendor = t.vendors.set_index("vendor_id")["name"].to_dict()
        self.person = t.people.set_index("person_id")["name"].to_dict()
        so = t.sales_orders.merge(t.customers, on="customer_id", how="left")
        self.customer_of = so.set_index("so_id")["name"].to_dict()
        self.due_of = so.set_index("so_id")["due_date"].to_dict()


def kpis(L: pd.DataFrame) -> dict:
    pv = L.planned_value.sum()
    ev = L.expected_value.sum()
    open_ = L[L.remaining > 0]
    return {
        "score": float(ev / pv) if pv else None,
        "planned_value": float(pv), "expected_value": float(ev),
        "value_at_risk": float(pv - ev), "built_value": float(L.built_value.sum()),
        "planned_qty": float(L.planned_qty.sum()), "expected_qty": float(L.expected_qty.sum()),
        "built_qty": float(L.built_qty.sum()),
        "lines": int(len(L)),
        "lines_built": int((L.remaining <= 0).sum()),
        "lines_on_track": int(((open_.readiness >= 0.9)).sum()),
        "lines_at_risk": int(((open_.readiness >= 0.5) & (open_.readiness < 0.9)).sum()),
        "lines_unlikely": int((open_.readiness < 0.5).sum()),
    }


def _group(L, by, extra=None):
    g = L.groupby(by).agg(planned_value=("planned_value", "sum"), expected_value=("expected_value", "sum"),
                          built_value=("built_value", "sum"), planned_qty=("planned_qty", "sum"),
                          expected_qty=("expected_qty", "sum"), lines=("plan_line_id", "size")).reset_index()
    g["score"] = g.expected_value / g.planned_value.replace(0, np.nan)
    g["value_at_risk"] = g.planned_value - g.expected_value
    return g


def top_blockers(r: Run) -> dict:
    """plan_line_id -> the part that most often holds it back."""
    if r.parts.empty:
        return {}
    p = r.parts[r.parts.p_blocker > 0.02].sort_values("p_blocker", ascending=False)
    return {k: g.iloc[0] for k, g in p.groupby("plan_line_id")}


def fairness(t: Tables, r: Run) -> dict:
    """Moving a hard build out of the month raises the score. So we also show orders due this
    month whose quantity isn't planned this month or earlier: they are risk the score can't see."""
    start = pd.Timestamp(r.month + "-01")
    end = start + pd.offsets.MonthEnd(0)
    so = t.sales_orders
    due = so[(so.due_date >= start) & (so.due_date <= end) & (so.status != "cancelled")]
    sol = t.sales_order_lines[t.sales_order_lines.so_id.isin(due.so_id)]
    plan = t.production_plan
    planned = plan[(plan.build_date <= end) & plan.so_id.isin(due.so_id)].groupby(["so_id", "fg_code"]).planned_qty.sum()
    later = plan[(plan.build_date > end) & plan.so_id.isin(due.so_id)].groupby(["so_id", "fg_code"]).planned_qty.sum()
    rows = []
    for x in sol.itertuples():
        gap = x.qty - planned.get((x.so_id, x.fg_code), 0)
        if gap > 0:
            rows.append({"so_id": x.so_id, "fg_code": x.fg_code, "qty_not_planned": float(gap),
                         "value": float(gap * x.unit_price),
                         "planned_later": float(min(later.get((x.so_id, x.fg_code), 0), gap))})
    late = r.lines[r.lines.scored].merge(so[["so_id", "due_date"]], on="so_id")
    late = late[late.build_date > late.due_date]
    return {
        "unplanned_value": float(sum(x["value"] for x in rows)),
        "unplanned_lines": rows,
        "orders_due": int(len(due)),
        "lines_planned_after_due_date": int(len(late)),
        "value_planned_after_due_date": float(late.planned_value.sum()),
    }


def summary(t: Tables, r: Run, n: Names) -> dict:
    L = r.lines[r.lines.scored].copy()
    tb = top_blockers(r)
    L["status"] = [status_of(x, rem <= 0) for x, rem in zip(L.readiness, L.remaining)]
    L["customer"] = L.so_id.map(n.customer_of)
    L["fg_name"] = L.fg_code.map(n.product)
    L["date"] = L.build_date.dt.strftime("%Y-%m-%d")
    L["past"] = L.build_date < r.as_of
    L["blocker_rm"] = L.plan_line_id.map(lambda k: tb[k].rm_code if k in tb else None)
    L["blocker_name"] = L.blocker_rm.map(lambda x: n.product.get(x) if x else None)
    L["blocker_p"] = L.plan_line_id.map(lambda k: float(tb[k].p_blocker) if k in tb else None)
    sup = r.supply
    flag_bom = set(r.parts[r.parts.bom_pending].plan_line_id) if not r.parts.empty else set()
    missing = set(map(tuple, sup[sup.stock_record_missing][["so_id", "rm_code"]].values)) if len(sup) else set()
    bom = t.bom
    rms_of = bom.groupby("fg_code").rm_code.apply(list).to_dict()
    L["flags"] = [
        ([f"BOM not approved"] if k in flag_bom else [])
        + (["Stock record missing (estimated)"] if any((so, rm) in missing for rm in rms_of.get(fg, [])) else [])
        + (["No sales price"] if pm else [])
        for k, so, fg, pm in zip(L.plan_line_id, L.so_id, L.fg_code, L.price_missing)
    ]
    # Value split used by the meter, tiles and day chart: what is built, plus the unbuilt
    # remainder of each line by that line's status. The four parts add up to the plan exactly.
    L["open_value"] = L.planned_value - L.built_value
    L["open_status"] = [statusish(x) for x in L.readiness]
    days = _group(L, "date")
    days["Built"] = days.built_value
    st = L.pivot_table(index="date", columns="open_status", values="open_value", aggfunc="sum", fill_value=0)
    for c in ["On track", "At risk", "Unlikely"]:
        days[c] = days.date.map(st[c]) if c in st else 0.0
    orders = _group(L, "so_id")
    orders["customer"] = orders.so_id.map(n.customer_of)
    orders["due_date"] = orders.so_id.map(lambda s: str(n.due_of[s].date()) if s in n.due_of else None)
    products = _group(L, "fg_code")
    products["name"] = products.fg_code.map(n.product)
    customers = _group(L, "customer")
    cols = ["plan_line_id", "date", "past", "so_id", "customer", "fg_code", "fg_name", "planned_qty", "built_qty",
            "remaining", "expected_qty", "readiness", "p_due", "unit_price", "planned_value", "expected_value",
            "value_at_risk", "status", "blocker_rm", "blocker_name", "blocker_p", "flags"]
    plan_kind = "draft" if (t.production_plan[t.production_plan.plan_line_id.isin(L.plan_line_id)].plan_status == "draft").any() else "final"
    return {
        "as_of": str(r.as_of.date()), "month": r.month, "plan_kind": plan_kind,
        "kpi": kpis(L), "fairness": fairness(t, r),
        "split": {"Built": float(L.built_value.sum()),
                  **{c: float(L[(L.open_status == c) & (L.open_value > 0)].open_value.sum())
                     for c in ["On track", "At risk", "Unlikely"]}},
        "split_lines": {"Built": int((L.built_qty > 0).sum()),
                        **{c: int(((L.open_status == c) & (L.open_value > 0)).sum())
                           for c in ["On track", "At risk", "Unlikely"]}},
        "days": records(days.sort_values("date")), "orders": records(orders.sort_values("value_at_risk", ascending=False)),
        "products": records(products.sort_values("value_at_risk", ascending=False)),
        "customers": records(customers.sort_values("value_at_risk", ascending=False)),
        "lines": records(L[cols].sort_values(["date", "so_id"])),
        "cancelled": records(r.cancelled[["plan_line_id", "build_date", "so_id", "fg_code", "planned_qty"]]),
        "carry_over_lines": int((~r.lines.scored).sum()),
        "meta": {**r.meta, "n_sims": r.cfg.n_sims},
    }


def chase(t: Tables, r: Run, n: Names, limit: int = 100) -> list[dict]:
    b = r.blockers.copy()
    if b.empty:
        return []
    b["customer"] = b.so_id.map(n.customer_of)
    if "value_unlocked" not in b:
        b["value_unlocked"] = np.nan
        b["score_gain_pts"] = np.nan
    # Rank by what fixing it actually brings back; when another part also blocks the same
    # lines that is lower than what it 'holds', and we say so.
    b["rank_value"] = b.value_unlocked.fillna(0) + 1e-6 * b.value_held
    b = b.sort_values(["rank_value", "value_held"], ascending=False)
    b["needs_other_parts_too"] = (b.value_unlocked.fillna(0) < 0.5 * b.value_held)
    by = {}
    for u in r.units:
        by.setdefault((u.so_id, u.rm_code), []).append(u)
    first_day = r.supply.set_index(["so_id", "rm_code"]).first_need_day.to_dict()
    out = []
    for i, x in enumerate(b.head(limit).itertuples(), 1):
        fd = first_day.get((x.so_id, x.rm_code))
        srcs = [unit_view(u, r.as_of, r.meta["end_day"], fd) for u in by.get((x.so_id, x.rm_code), [])]
        for s in srcs:
            s["vendor"] = n.vendor.get(s["vendor_id"])
        d = {k: _clean(v) for k, v in x._asdict().items() if k != "Index"}
        d.update(rank=i, sources=srcs,
                 first_need_date=str((r.as_of + pd.Timedelta(days=int(fd))).date()) if fd is not None and fd < 10**5 else None)
        out.append(d)
    return out


def line_detail(t: Tables, r: Run, n: Names, plan_line_id: str) -> dict:
    L = r.lines.set_index("plan_line_id")
    if plan_line_id not in L.index:
        raise KeyError(plan_line_id)
    ln = L.loc[plan_line_id]
    p = r.parts[r.parts.plan_line_id == plan_line_id].copy() if not r.parts.empty else pd.DataFrame()
    sup = r.supply.set_index(["so_id", "rm_code"])
    by = {}
    for u in r.units:
        by.setdefault((u.so_id, u.rm_code), []).append(u)
    vs = r.sup.stats
    parts = []
    for x in p.sort_values(["p_blocker", "p_short"], ascending=False).itertuples():
        s = sup.loc[(x.so_id, x.rm_code)] if (x.so_id, x.rm_code) in sup.index else None
        srcs = [unit_view(u, r.as_of, r.meta["end_day"], int(ln.due_day)) for u in by.get((x.so_id, x.rm_code), [])]
        for sv in srcs:
            sv["vendor"] = n.vendor.get(sv["vendor_id"])
            sv["buyer"] = n.person.get(sv["buyer_id"])
            if sv["vendor_id"] in vs.index:
                st = vs.loc[sv["vendor_id"]]
                sv["vendor_median_delay_days"] = float(st.km_median_slip)
                sv["vendor_on_time_share"] = float(st.on_time_share)
                sv["vendor_reject_rate"] = float(st.reject_rate)
        parts.append({
            "rm_code": x.rm_code, "rm_name": n.product.get(x.rm_code), "need_this_line": float(x.need),
            "order_need_total": None if s is None else float(s.need),
            "order_stock": None if s is None else float(s.stock),
            "order_incoming": None if s is None else float(s.incoming),
            "gap_if_all_arrive": None if s is None else float(s.gap_if_all_arrive),
            "stock_record_missing": False if s is None else bool(s.stock_record_missing),
            "p_short": float(x.p_short), "p_blocker": float(x.p_blocker), "bom_pending": bool(x.bom_pending),
            "sources": srcs,
        })
    shared = [{"rm_code": rm, "rm_name": n.product.get(rm)}
              for rm in t.bom[t.bom.fg_code == ln.fg_code].rm_code if rm in t.free_rms]
    return {
        "plan_line_id": plan_line_id, "so_id": ln.so_id, "customer": n.customer_of.get(ln.so_id),
        "fg_code": ln.fg_code, "fg_name": n.product.get(ln.fg_code), "date": str(ln.build_date.date()),
        "planned_qty": float(ln.planned_qty), "built_qty": float(ln.built_qty),
        "expected_qty": float(ln.expected_qty), "readiness": float(ln.readiness), "p_due": float(ln.p_due),
        "planned_value": float(ln.planned_value), "expected_value": float(ln.expected_value),
        "status": status_of(float(ln.readiness), ln.remaining <= 0),
        "parts": parts, "shared_stock_parts": shared,
    }


def suppliers(t: Tables, r: Run, n: Names) -> list[dict]:
    s = r.sup.stats.reset_index().rename(columns={"index": "vendor_id"})
    s["name"] = s.vendor_id.map(n.vendor)
    s = s.merge(t.vendors[["vendor_id", "lane", "country"]], on="vendor_id", how="left")
    held = r.blockers.merge(pd.DataFrame([{"so_id": u.so_id, "rm_code": u.rm_code, "vendor_id": u.vendor_id}
                                          for u in r.units if u.vendor_id]).drop_duplicates(["so_id", "rm_code"]),
                            on=["so_id", "rm_code"], how="left") if not r.blockers.empty else pd.DataFrame()
    if len(held):
        s["value_held"] = s.vendor_id.map(held.groupby("vendor_id").value_held.sum()).fillna(0)
    else:
        s["value_held"] = 0.0
    return records(s.sort_values("value_held", ascending=False))
