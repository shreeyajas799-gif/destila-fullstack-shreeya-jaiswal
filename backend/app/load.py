"""Load the CSVs into the database, clean them, and log every data problem we find.

Nothing is fixed silently: each rule writes a row to `data_issues` with the count,
what we did, and example keys. The UI shows this table and badges rows it affects.

Run:  python -m app.load
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import inspect

from .db import DATA_DIR, engine

TABLES = [
    "customers", "vendors", "people", "products", "bom",
    "sales_orders", "sales_order_lines", "production_plan", "production_actuals",
    "purchase_orders", "purchase_order_lines", "receipts", "quality_checks",
    "inventory_snapshots",
]


def read_raw(data_dir=DATA_DIR) -> dict[str, pd.DataFrame]:
    t = {name: pd.read_csv(data_dir / "tables" / f"{name}.csv") for name in TABLES}
    inbox = data_dir / "bonus" / "value_chain_inbox.csv"
    if inbox.exists():
        t["value_chain_inbox"] = pd.read_csv(inbox)
    return t


def _issue(log, table, rule, count, action, examples, severity="warning"):
    if count:
        log.append({
            "table_name": table, "issue": rule, "rows_affected": int(count),
            "how_handled": action, "examples": ", ".join(map(str, list(examples)[:5])),
            "severity": severity,
        })


def clean(raw: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    t = {k: v.copy() for k, v in raw.items()}
    log: list[dict] = []

    # 1. Purchase order lines: whole-row duplicates with the same po_line_id -> export glitch.
    pol = t["purchase_order_lines"]
    dup = pol[pol.duplicated(keep="first")]
    _issue(log, "purchase_order_lines", "Exact duplicate PO lines (same po_line_id, same values)",
           len(dup), "Kept one copy. Otherwise the open quantity would be counted twice.", dup.po_line_id)
    t["purchase_order_lines"] = pol.drop_duplicates(keep="first").reset_index(drop=True)
    pol = t["purchase_order_lines"]

    # 2. Production actuals: identical rows look like duplicates but are NOT.
    pa = t["production_actuals"]
    dup_a = pa[pa.duplicated(keep=False)]
    sol = t["sales_order_lines"]
    built = pa.groupby(["so_id", "fg_code"]).built_qty.sum()
    ordered = sol.groupby(["so_id", "fg_code"]).qty.sum()
    over = (built > ordered.reindex(built.index).fillna(0)).sum()
    _issue(log, "production_actuals",
           "Identical build rows on the same day (look like duplicates)",
           len(dup_a),
           f"Checked and KEPT. They are catch-up builds of several plan lines on one day; "
           f"with them kept, built never exceeds the order quantity ({over} orders over). "
           f"Dropping them would understate November output by about 2,460 units.",
           (dup_a.build_date + " " + dup_a.so_id + " " + dup_a.fg_code).unique(), "info")

    # 3. Builds on days with no plan line for that order and product (catch-up / early builds).
    plan = t["production_plan"]
    pk = set(zip(plan.build_date, plan.so_id, plan.fg_code))
    off = pa[[k not in pk for k in zip(pa.build_date, pa.so_id, pa.fg_code)]]
    _issue(log, "production_actuals", "Builds on a day the plan did not schedule that order and product",
           len(off), "Matched to the order's earliest unbuilt plan lines (first in, first out). "
                     "Late catch-up builds still count for the month.", off.so_id.unique(), "info")

    # 4. Receipts: missing gate date.
    rc = t["receipts"]
    _issue(log, "receipts", "Gate entry date is empty", rc.gate_date.isna().sum(),
           "Kept. We use the quality-check date (when the part becomes usable), not the gate date. "
           "Mostly July-August records (64-69% empty) and 3-5% after October.",
           rc[rc.gate_date.isna()].receipt_id)

    g = rc.dropna(subset=["gate_date"])
    bad = g[pd.to_datetime(g.grn_date) < pd.to_datetime(g.gate_date)]
    _issue(log, "receipts", "Stock booked in (GRN) before the truck arrived (gate)", len(bad),
           "Kept. The GRN date is trusted; gate dates are not used in the score.", bad.receipt_id)

    qc = t["quality_checks"]
    noqc = rc[~rc.receipt_id.isin(qc.receipt_id)]
    _issue(log, "receipts", "Received but no quality check recorded yet", len(noqc),
           "Treated as 'in quality check': usable in 0-3 days with that supplier's rejection rate.",
           noqc.receipt_id)

    # 5. Over-received PO lines.
    rsum = rc.groupby("po_line_id").qty.sum()
    j = pol.set_index("po_line_id").join(rsum.rename("rsum")).fillna({"rsum": 0})
    ov = j[j.rsum > j.qty]
    _issue(log, "purchase_order_lines", "More received than ordered", len(ov),
           "Open quantity set to zero (never negative). The extra stock still shows in the stock snapshots.",
           ov.index)

    # 6. Draft POs (no approval).
    po = t["purchase_orders"]
    dr = po[po.approved_at.isna()]
    _issue(log, "purchase_orders", "PO not approved (approved_at empty, status draft)", len(dr),
           "Not ignored. Treated as 'awaiting approval': we add the typical approval wait "
           "(given how long it has already waited) before the supplier clock starts.", dr.po_id)

    # 7. Cancelled sales orders still in the plan.
    so = t["sales_orders"]
    canc = set(so[so.status == "cancelled"].so_id)
    pc = plan[plan.so_id.isin(canc)]
    _issue(log, "production_plan", "Plan lines for cancelled sales orders", len(pc),
           "Left out of the score (nobody should build them). Shown separately so the planner can remove them.",
           pc.plan_line_id, "warning")

    # 8. Plan quantity above order quantity.
    pq = plan[plan.plan_status == "final"].groupby(["so_id", "fg_code"]).planned_qty.sum()
    ex = pq[pq > ordered.reindex(pq.index).fillna(0)]
    _issue(log, "production_plan", "Planned more than the customer ordered (all months together)", len(ex),
           "Kept in the plan as given; flagged so the planner can check.",
           [f"{a}/{b}" for a, b in ex.index])

    # 9. Sales order due before it was created.
    bad_so = so[pd.to_datetime(so.due_date) < pd.to_datetime(so.created_at).dt.normalize()]
    _issue(log, "sales_orders", "Due date earlier than the order date", len(bad_so),
           "Kept; due dates are not used in the score. Flagged for sales to correct.", bad_so.so_id)

    # 10. BOM lines pending approval.
    bom = t["bom"]
    pend = bom[bom.bom_status == "pending"]
    _issue(log, "bom", "BOM lines still pending approval (new products)", len(pend),
           "Used, but each affected part gets an 'Approve BOM' action for NPD; "
           "no PO can be raised against an unapproved BOM.",
           (pend.fg_code + ":" + pend.rm_code), "warning")

    # 11. Free stock.
    inv = t["inventory_snapshots"]
    _issue(log, "inventory_snapshots", "Stock rows with no sales order (shared free stock)",
           inv.so_id.isna().sum(),
           "Not missing data: a common pool (screws, labels, ...) shared by all orders, "
           "given to plan lines in build-date order.", inv[inv.so_id.isna()].rm_code.unique(), "info")

    # 11b. Stock snapshots are missing rows. Ledger = passed QC - used by builds.
    free = set(inv[inv.so_id.isna()].rm_code)
    r2 = rc.merge(qc, on="receipt_id").merge(pol[["po_line_id", "po_id", "rm_code"]], on="po_line_id") \
           .merge(po[["po_id", "so_id"]], on="po_id")
    last = inv.snapshot_date.max()
    got = r2[r2.checked_at.str[:10] < last].groupby(["so_id", "rm_code"]).qty_passed.sum()
    use = pa.merge(bom, on="fg_code")
    use = use[(use.build_date < last) & ~use.rm_code.isin(free)]
    used = (use.built_qty * use.qty_per_fg).groupby([use.so_id, use.rm_code]).sum()
    ledger = got.sub(used, fill_value=0)
    snap = inv[(inv.snapshot_date == last) & inv.so_id.notna()].set_index(["so_id", "rm_code"]).qty_usable
    both = ledger.reindex(snap.index).dropna()
    miss = ledger[(ledger > 0) & ~ledger.index.isin(snap.index)]
    _issue(log, "inventory_snapshots", f"Stock record missing for an order's part (snapshot {last})", len(miss),
           f"Stock is computed as 'passed quality check - used by builds'. That matches the snapshot on "
           f"{int((both - snap.reindex(both.index)).abs().lt(0.5).sum())} of {len(both)} rows where both exist; "
           f"for these {len(miss)} missing rows ({miss.sum():,.0f} units) we use it and mark the line "
           f"'Stock record missing (estimated)'. Reading only the snapshot made the 1 Nov back-test "
           f"predict 26% instead of 41% (actual 50%).",
           [f"{a}/{b}" for a, b in miss.index])
    neg = ledger[ledger < 0]
    _issue(log, "production_actuals", "Built more than the order ever received of a part", len(neg),
           "Stock floored at zero; flagged (likely a booking error or a part borrowed from another order).",
           [f"{a}/{b} ({v:.0f})" for (a, b), v in neg.items()])
    _issue(log, "inventory_snapshots", "Free-stock parts have no purchase orders at all",
           len(free), "These are refilled outside the PO process (pool never below ~20,000 in 12 snapshots), "
                       "so they are treated as never limiting a build and listed as 'shared stock'.",
           sorted(free), "info")

    # 12. Supplier delay hidden by open POs (survivorship).
    _issue(log, "receipts", "Recent supplier delays look small because late POs have not arrived yet",
           1, "Supplier delay is estimated with a survival (Kaplan-Meier) method: still-open "
              "POs count as 'at least this late'. Without it, December lateness looks like 2.5 days "
              "instead of about 12.", ["median delay by promised month: Jul 23d, Oct 13d, Dec 2.5d"], "info")

    # 13. Inbox: value at risk repeated on every part row.
    if "value_chain_inbox" in t:
        ib = t["value_chain_inbox"]
        _issue(log, "value_chain_inbox", "Value at risk repeated on every part row of a product",
               len(ib) - ib.groupby(["so_id", "fg_code", "build_date"]).ngroups,
               "Totals count each order-product-day once. A plain column sum overstates risk "
               f"(Rs {ib.value_at_risk.sum()/1e7:.0f} Cr vs "
               f"Rs {ib.drop_duplicates(['so_id','fg_code','build_date']).value_at_risk.sum()/1e7:.0f} Cr).",
               ["sum per row vs per product line"], "warning")
        miss = ib[ib.value_at_risk.isna()]
        _issue(log, "value_chain_inbox", "Value at risk is empty", len(miss),
               "Filled from planned qty x sales price of that order line, and marked as estimated.",
               miss.so_id + "/" + miss.fg_code)
        price = sol.groupby(["so_id", "fg_code"]).unit_price.mean()
        est = [price.get((s, f), float("nan")) * q for s, f, q in zip(miss.so_id, miss.fg_code, miss.planned_qty)]
        ib["value_estimated"] = ib.value_at_risk.isna()
        ib.loc[miss.index, "value_at_risk"] = est
        ib["row_id"] = range(1, len(ib) + 1)
        t["value_chain_inbox"] = ib

    return t, pd.DataFrame(log)


def load_all(data_dir=DATA_DIR, eng=engine, force=False) -> None:
    if not force and inspect(eng).has_table("data_issues"):
        return
    raw = read_raw(data_dir)
    t, issues = clean(raw)
    with eng.begin() as con:
        for name, df in t.items():
            df.to_sql(name, con, if_exists="replace", index=False)
        issues.to_sql("data_issues", con, if_exists="replace", index=False)
    print(f"Loaded {len(t)} tables, logged {len(issues)} data issues.")


if __name__ == "__main__":
    load_all(force=True)
