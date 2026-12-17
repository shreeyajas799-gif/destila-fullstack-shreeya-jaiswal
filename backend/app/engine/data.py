"""Read the cleaned tables once and give an 'as of' view of them.

as_of = the morning of that date. Anything dated before it is known; a stock
snapshot dated on it is known (snapshots are taken at the start of the day,
checked against receipts and builds in 02_DATA_NOTES.md).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import pandas as pd

from ..db import engine

DATE_COLS = {
    "sales_orders": ["created_at", "due_date"],
    "production_plan": ["build_date"],
    "production_actuals": ["build_date"],
    "purchase_orders": ["created_at", "approved_at"],
    "purchase_order_lines": ["promised_date"],
    "receipts": ["gate_date", "grn_date"],
    "quality_checks": ["checked_at"],
    "inventory_snapshots": ["snapshot_date"],
}


@dataclass
class Tables:
    t: dict

    def __getattr__(self, name):
        try:
            return self.__dict__["t"][name]
        except KeyError as e:
            raise AttributeError(name) from e


def prepare(raw: dict[str, pd.DataFrame]) -> Tables:
    t = {k: v.copy() for k, v in raw.items()}
    for name, cols in DATE_COLS.items():
        for c in cols:
            t[name][c] = pd.to_datetime(t[name][c])
    # Handy joins used everywhere.
    rc = t["receipts"].merge(t["quality_checks"], on="receipt_id", how="left")
    rc = rc.merge(t["purchase_order_lines"][["po_line_id", "po_id", "rm_code"]], on="po_line_id", how="left")
    rc = rc.merge(t["purchase_orders"][["po_id", "so_id", "vendor_id"]], on="po_id", how="left")
    rc["usable_date"] = rc.checked_at.dt.normalize()
    t["receipts_full"] = rc
    pol = t["purchase_order_lines"].merge(t["purchase_orders"], on="po_id", how="left")
    pol = pol.merge(t["vendors"][["vendor_id", "name", "lane"]].rename(columns={"name": "vendor_name"}),
                    on="vendor_id", how="left")
    t["po_lines_full"] = pol
    price = t["sales_order_lines"].groupby(["so_id", "fg_code"]).unit_price.mean().rename("unit_price")
    t["so_price"] = price
    t["free_rms"] = set(t["inventory_snapshots"][t["inventory_snapshots"].so_id.isna()].rm_code)
    return Tables(t)


@lru_cache(maxsize=1)
def tables_from_db() -> Tables:
    names = ["customers", "vendors", "people", "products", "bom", "sales_orders", "sales_order_lines",
             "production_plan", "production_actuals", "purchase_orders", "purchase_order_lines",
             "receipts", "quality_checks", "inventory_snapshots"]
    with engine.connect() as con:
        raw = {n: pd.read_sql_table(n, con) for n in names}
    return prepare(raw)


def person(t: Tables, role: str) -> tuple[str, str]:
    p = t.people[t.people.role == role].iloc[0]
    return p.person_id, p["name"]
