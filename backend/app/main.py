"""HTTP API for the Plan Readiness Score."""
from __future__ import annotations

import json
from functools import lru_cache

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import views
from .db import engine
from .engine.backtest import full_report
from .engine.data import tables_from_db
from .engine.model import Config, run
from .load import load_all

TODAY = "2026-12-15"
MONTHS = [
    {"month": "2026-10", "label": "October 2026", "kind": "History"},
    {"month": "2026-11", "label": "November 2026", "kind": "History"},
    {"month": "2026-12", "label": "December 2026", "kind": "This month"},
    {"month": "2027-01", "label": "January 2027", "kind": "Next month (draft plan)"},
]

app = FastAPI(title="Destila Plan Readiness API", version="1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.on_event("startup")
def _startup():
    load_all()          # loads the CSVs on first start, no-op afterwards
    tables_from_db()


def T():
    return tables_from_db()


@lru_cache(maxsize=1)
def names():
    return views.Names(T())


@lru_cache(maxsize=32)
def _run(as_of: str, month: str, overrides_json: str = "[]"):
    try:
        return run(T(), as_of, month, Config(), overrides=json.loads(overrides_json))
    except ValueError as e:
        raise HTTPException(400, str(e))


def _check(as_of: str, month: str):
    try:
        a = pd.Timestamp(as_of)
    except Exception:
        raise HTTPException(400, "as_of must be YYYY-MM-DD")
    if a < pd.Timestamp("2026-10-05") or a > pd.Timestamp("2027-01-31"):
        raise HTTPException(400, "as_of must be between 2026-10-05 (first stock snapshot) and 2027-01-31")
    if month not in {m["month"] for m in MONTHS}:
        raise HTTPException(400, f"month must be one of {[m['month'] for m in MONTHS]}")


@app.get("/api/health")
def health():
    return {"ok": True, "db": engine.url.get_backend_name()}


@app.get("/api/meta")
def meta():
    return {"today": TODAY, "months": MONTHS, "default_month": "2026-12",
            "people": views.records(T().people)}


@app.get("/api/summary")
def summary(as_of: str = TODAY, month: str = "2026-12"):
    _check(as_of, month)
    return views.summary(T(), _run(as_of, month), names())


@app.get("/api/chase")
def chase(as_of: str = TODAY, month: str = "2026-12", limit: int = Query(100, le=500)):
    _check(as_of, month)
    return views.chase(T(), _run(as_of, month), names(), limit)


@app.get("/api/line/{plan_line_id}")
def line(plan_line_id: str, as_of: str = TODAY, month: str = "2026-12"):
    _check(as_of, month)
    try:
        return views.line_detail(T(), _run(as_of, month), names(), plan_line_id)
    except KeyError:
        raise HTTPException(404, f"{plan_line_id} is not in the {month} plan")


@app.get("/api/suppliers")
def suppliers(as_of: str = TODAY, month: str = "2026-12"):
    _check(as_of, month)
    return views.suppliers(T(), _run(as_of, month), names())


class Override(BaseModel):
    type: str = Field(description="po_line_arrives | po_date_moves | part_arrives")
    date: str
    po_line_id: str | None = None
    po_id: str | None = None
    so_id: str | None = None
    rm_code: str | None = None
    qty: float | None = None


class WhatIf(BaseModel):
    as_of: str = TODAY
    month: str = "2026-12"
    overrides: list[Override]


@app.post("/api/whatif")
def whatif(req: WhatIf):
    _check(req.as_of, req.month)
    ov = [o.model_dump(exclude_none=True) for o in req.overrides]
    for o in ov:
        if o["type"] not in ("po_line_arrives", "po_date_moves", "part_arrives"):
            raise HTTPException(400, f"unknown override type {o['type']}")
    base = _run(req.as_of, req.month)
    new = _run(req.as_of, req.month, json.dumps(ov, sort_keys=True))
    b = base.lines[base.lines.scored].set_index("plan_line_id")
    w = new.lines[new.lines.scored].set_index("plan_line_id")
    d = (w.expected_value - b.expected_value)
    changed = d[d.abs() > 1].sort_values(ascending=False)
    n = names()
    return {
        "before": views.kpis(base.lines[base.lines.scored]),
        "after": views.kpis(new.lines[new.lines.scored]),
        "changed_lines": [{"plan_line_id": k, "date": str(b.loc[k].build_date.date()), "so_id": b.loc[k].so_id,
                           "fg_name": n.product.get(b.loc[k].fg_code),
                           "readiness_before": float(b.loc[k].readiness), "readiness_after": float(w.loc[k].readiness),
                           "value_change": float(v)} for k, v in changed.head(30).items()],
        "overrides": ov,
    }


@app.get("/api/whatif/options")
def whatif_options(as_of: str = TODAY, month: str = "2026-12"):
    """Open PO lines that matter for this month, for the what-if picker."""
    _check(as_of, month)
    r = _run(as_of, month)
    n = names()
    held = r.blockers.set_index(["so_id", "rm_code"]).value_held.to_dict() if not r.blockers.empty else {}
    rows = []
    for u in r.units:
        if u.kind in ("po_open", "po_draft", "in_qc"):
            v = views.unit_view(u, r.as_of, r.meta["end_day"])
            rows.append({**v, "so_id": u.so_id, "rm_code": u.rm_code, "rm_name": n.product.get(u.rm_code),
                         "vendor": n.vendor.get(u.vendor_id), "value_held": float(held.get((u.so_id, u.rm_code), 0))})
    rows.sort(key=lambda x: -x["value_held"])
    return rows


@lru_cache(maxsize=1)
def _backtest():
    return full_report(T())


@app.get("/api/backtest")
def backtest():
    return _backtest()


@app.get("/api/data-issues")
def data_issues():
    with engine.connect() as con:
        return views.records(pd.read_sql_table("data_issues", con))


@app.get("/api/inbox")
def inbox():
    with engine.connect() as con:
        return views.records(pd.read_sql_table("value_chain_inbox", con))
