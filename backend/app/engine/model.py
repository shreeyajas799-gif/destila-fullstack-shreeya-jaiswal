"""The Plan Readiness model.

Question it answers: of the value planned for this month, how much do we
expect to be built by the end of the month?

How:
  1. Credit what is already built (builds matched to plan lines first-in-first-out).
  2. For each order, list every part's supply: stock held for the order, a share
     of free stock, parts in quality check, and open POs.
  3. Simulate the rest of the month `n_sims` times. In each run every open PO gets
     an arrival day drawn from that supplier's real delay history, given how late
     it already is. All lines of one PO share one draw (they travel on the same truck).
  4. Walk the order's plan lines in date order. A line builds as far as its
     scarcest part allows; built lines consume parts so later lines can't reuse them.
  5. Readiness = average share built across runs. A part 'holds back' a line in a
     run when it is the scarcest part and the line can't fully build.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

import numpy as np
import pandas as pd
from scipy.special import ndtr

from .data import Tables, person
from .outcome import allocate_builds
from .supplier import GRID, fit, sample_approval_wait

QC_LAG_DAYS = np.array([0, 1, 2, 2, 2, 3])   # empirical GRN -> quality pass (median 2, max 3)


@dataclass(frozen=True)
class Config:
    n_sims: int = 500
    seed: int = 7
    use_history: bool = True      # False: believe promised dates (the naive baseline)
    censoring: bool = True        # count still-open POs as 'at least this late'
    age_conditioning: bool = True # a PO that is already late is judged by what's left of the curve
    same_truck: bool = True       # lines on one PO arrive together
    approval_wait: bool = True    # unapproved POs wait for approval first
    order_corr: float = 0.0       # how much one order's POs run early/late together (0 = independent)

    def key(self):
        return tuple(asdict(self).items())


def month_bounds(month: str) -> tuple[pd.Timestamp, pd.Timestamp]:
    start = pd.Timestamp(month + "-01")
    end = start + pd.offsets.MonthEnd(0)
    return start, end


def plan_lines_for(t: Tables, month: str) -> pd.DataFrame:
    """Plan lines of `month`: the final version if one exists, else the draft."""
    start, end = month_bounds(month)
    p = t.production_plan
    p = p[(p.build_date >= start) & (p.build_date <= end)]
    if (p.plan_status == "final").any():
        return p[p.plan_status == "final"]
    return p


@dataclass
class Unit:
    """One source of a part for an order: an open PO line, a receipt in QC, or a what-if."""
    uid: str
    so_id: str
    rm_code: str
    qty: float
    kind: str                     # po_open | po_draft | in_qc | whatif
    po_id: str | None = None
    po_line_id: str | None = None
    vendor_id: str | None = None
    buyer_id: str | None = None
    promised: pd.Timestamp | None = None
    arrivals: np.ndarray | None = None   # day index (0 = as_of) per simulation
    qty_sims: np.ndarray | None = None   # usable qty per simulation (after random rejections)

    def q(self):
        return self.qty if self.qty_sims is None else self.qty_sims


@dataclass
class Run:
    as_of: pd.Timestamp
    month: str
    cfg: Config
    lines: pd.DataFrame                  # scored + carry lines with results
    parts: pd.DataFrame                  # per line x part explanation
    supply: pd.DataFrame                 # per order x part supply picture
    units: list[Unit]
    blockers: pd.DataFrame               # per order x part: value held back
    sup: Any
    cancelled: pd.DataFrame
    meta: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- inputs

def stock_as_of(t: Tables, as_of: pd.Timestamp) -> tuple[dict, set, pd.Timestamp]:
    """Usable stock per (order, part) on the morning of as_of.

    Stock = parts that passed quality check before as_of - parts used by builds before as_of.
    This ledger equals the stock snapshot on 2,433 of 2,434 (order, part) rows where both exist,
    but the snapshots simply have no row for some pairs (88 on 15 Dec, 27,414 units). Reading
    only the snapshot would call those parts missing and wrongly block the build.
    Returns (stock, pairs missing from the latest snapshot, snapshot date used for the check).
    """
    inv = t.inventory_snapshots
    snaps = inv.snapshot_date[inv.snapshot_date <= as_of]
    if snaps.empty:
        raise ValueError("No stock snapshot on or before this date (first one is 2026-10-05).")
    s = snaps.max()
    rc = t.receipts_full
    got = rc[rc.usable_date < as_of].groupby(["so_id", "rm_code"]).qty_passed.sum()
    act = t.production_actuals
    act = act[act.build_date < as_of].merge(t.bom, on="fg_code")
    act = act[~act.rm_code.isin(t.free_rms)]
    used = (act.built_qty * act.qty_per_fg).groupby([act.so_id, act.rm_code]).sum()
    ledger = got.sub(used, fill_value=0).clip(lower=0)
    snap = inv[(inv.snapshot_date == s) & inv.so_id.notna()]
    in_snap = set(zip(snap.so_id, snap.rm_code))
    missing = {k for k, v in ledger.items() if v > 0 and k not in in_snap}
    return ledger[ledger > 0].to_dict(), missing, s


def supply_units(t: Tables, as_of: pd.Timestamp, so_ids: set, sup, cfg: Config,
                 rng: np.random.Generator, overrides: list[dict]) -> list[Unit]:
    n = cfg.n_sims
    day = lambda d: (d - as_of).days
    units: list[Unit] = []
    ov_line = {o["po_line_id"]: pd.Timestamp(o["date"]) for o in overrides if o.get("type") == "po_line_arrives"}
    ov_po = {o["po_id"]: pd.Timestamp(o["date"]) for o in overrides if o.get("type") == "po_date_moves"}

    def rejects(vendor_id):
        """Share of a delivery that passes quality check, per simulation."""
        if not cfg.use_history or vendor_id not in sup.stats.index:
            return np.ones(n)
        st = sup.stats.loc[vendor_id]
        hit = rng.random(n) < st.reject_chance
        return np.where(hit, 1 - st.reject_size, 1.0)

    # Receipts already booked in but not yet through quality check.
    rc = t.receipts_full
    inqc = rc[(rc.grn_date < as_of) & ~(rc.usable_date < as_of) & rc.so_id.isin(so_ids)]
    for r in inqc.itertuples():
        lag = rng.choice(QC_LAG_DAYS, size=n)
        arr = np.maximum(day(r.grn_date) + lag, rng.integers(0, 3, size=n))
        units.append(Unit(f"qc:{r.receipt_id}", r.so_id, r.rm_code, float(r.qty), "in_qc",
                          po_id=r.po_id, po_line_id=r.po_line_id, vendor_id=r.vendor_id, arrivals=arr,
                          qty_sims=r.qty * rejects(r.vendor_id)))

    # Open PO quantity (ordered minus received before as_of).
    pol = t.po_lines_full
    pol = pol[(pol.created_at < as_of) & pol.so_id.isin(so_ids)]
    rec = rc[rc.grn_date < as_of].groupby("po_line_id").qty.sum()
    pol = pol.assign(open=(pol.qty - pol.po_line_id.map(rec).fillna(0)).clip(lower=0))
    pol = pol[pol.open > 0]
    # One shared draw per PO (same truck). POs of one order are also tied together by
    # `order_corr` through a Gaussian copula: when a buyer chases an order, all its POs move.
    z_so = {so: rng.standard_normal(n) for so in pol.so_id.unique()}
    rho = cfg.order_corr
    u_po = {po: ndtr(np.sqrt(rho) * z_so[so] + np.sqrt(1 - rho) * rng.standard_normal(n))
            for po, so in pol.drop_duplicates("po_id")[["po_id", "so_id"]].itertuples(index=False)}
    for r in pol.itertuples():
        approved = pd.notna(r.approved_at) and r.approved_at < as_of
        promised = ov_po.get(r.po_id, r.promised_date)
        u = u_po[r.po_id] if cfg.same_truck else rng.random(n)
        p = day(promised)
        if r.po_line_id in ov_line:
            arr = np.full(n, float(max(day(ov_line[r.po_line_id]), 0)))
        elif not cfg.use_history:
            arr = np.full(n, float(max(p, 0)))
        elif approved:
            F = sup.F(r.vendor_id)
            if cfg.age_conditioning and p < 0:
                c = -p - 1                                   # it has been late at least this long
                lo = F[min(max(c - GRID[0], 0), len(GRID) - 1)]
                u2 = lo + u * (1 - lo)
                arr = p + sup.quantile(r.vendor_id, u2)
            else:
                arr = p + sup.quantile(r.vendor_id, u)
            arr = np.maximum(arr, 0)
        else:
            shift = np.zeros(n)
            if cfg.approval_wait:
                waited = (as_of - r.created_at).total_seconds() / 86400
                wait = sample_approval_wait(sup.approval_hours, waited, rng.random(n))
                shift = np.maximum(waited + wait - 0.5, 0)   # the supplier clock starts at approval
            arr = np.maximum(p + shift + sup.quantile(r.vendor_id, u), 0)
        units.append(Unit(f"po:{r.po_line_id}", r.so_id, r.rm_code, float(r.open),
                          "po_open" if approved else "po_draft", po_id=r.po_id, po_line_id=r.po_line_id,
                          vendor_id=r.vendor_id, buyer_id=r.buyer_id, promised=promised,
                          arrivals=np.ceil(arr), qty_sims=r.open * rejects(r.vendor_id)))

    # What-if: a part shows up (extra stock) on a date.
    for i, o in enumerate(o for o in overrides if o.get("type") == "part_arrives"):
        units.append(Unit(f"whatif:{i}", o["so_id"], o["rm_code"], float(o["qty"]), "whatif",
                          arrivals=np.full(n, float(max(day(pd.Timestamp(o["date"])), 0)))))
    return units


# --------------------------------------------------------------------------- simulation

def simulate_order(lines: pd.DataFrame, bom: dict, stock: dict, units: list[Unit], n: int,
                   end_day: int, extra: dict | None = None):
    """Simulate one order. lines must be sorted by due day (carry-over first).

    Returns per line: f_end (n,), f_due (n,); per (line, part): ratio at month end (n,).
    """
    parts = sorted({rm for fg in lines.fg_code for rm in bom.get(fg, {})})
    by_part = {rm: [u for u in units if u.rm_code == rm] for rm in parts}
    if extra:
        for rm, u in extra.items():
            by_part.setdefault(rm, []).append(u)
    consumed = {rm: np.zeros(n) for rm in parts}

    def avail(rm, d):
        a = np.full(n, float(stock.get(rm, 0.0)))
        for u in by_part.get(rm, []):
            a = a + u.q() * (u.arrivals <= d)
        return a - consumed[rm]

    out = []
    for ln in lines.itertuples():
        need = {rm: q * ln.remaining for rm, q in bom.get(ln.fg_code, {}).items()}
        if ln.remaining <= 0 or not need:
            out.append((np.ones(n), np.ones(n), {}))
            continue
        r_end = {rm: np.clip(avail(rm, end_day) / need[rm], 0, None) for rm in need}
        r_due = {rm: np.clip(avail(rm, ln.due_day) / need[rm], 0, None) for rm in need}
        f_end = np.clip(np.min(np.vstack(list(r_end.values())), axis=0), 0, 1)
        f_due = np.clip(np.min(np.vstack(list(r_due.values())), axis=0), 0, 1)
        if end_day < 0:                       # month already over: nothing more can be built
            f_end = np.zeros(n); f_due = np.zeros(n)
        for rm in need:
            consumed[rm] += f_end * need[rm]
        out.append((f_end, f_due, r_end))
    return out


def run(t: Tables, as_of: str | pd.Timestamp, month: str, cfg: Config = Config(),
        overrides: list[dict] | None = None, chase_gain: bool = True,
        horizon_end: str | pd.Timestamp | None = None) -> Run:
    """horizon_end: score only lines planned up to this day, and count builds up to it
    (used by the 1 December back-test, where actuals stop on 14 December)."""
    as_of = pd.Timestamp(as_of)
    overrides = overrides or []
    rng = np.random.default_rng(cfg.seed)
    start, end = month_bounds(month)
    if horizon_end is not None:
        end = min(end, pd.Timestamp(horizon_end))
    end_day = (end - as_of).days
    sup = fit(t, as_of, censoring=cfg.censoring)

    cancelled_ids = set(t.sales_orders[t.sales_orders.status == "cancelled"].so_id)
    plan = t.production_plan
    month_lines = plan_lines_for(t, month)
    month_lines = month_lines[month_lines.build_date <= end]
    cancelled = month_lines[month_lines.so_id.isin(cancelled_ids)].copy()
    month_lines = month_lines[~month_lines.so_id.isin(cancelled_ids)]
    finals = plan[(plan.plan_status == "final") & ~plan.so_id.isin(cancelled_ids)]
    universe = pd.concat([finals, month_lines]).drop_duplicates("plan_line_id")
    alloc = allocate_builds(universe, t.production_actuals, cutoff=as_of)
    alloc["remaining"] = alloc.planned_qty - alloc.built_qty
    alloc["scored"] = alloc.plan_line_id.isin(month_lines.plan_line_id)
    so_ids = set(month_lines.so_id)
    carry = alloc[(~alloc.scored) & (alloc.build_date < start) & (alloc.remaining > 0) & alloc.so_id.isin(so_ids)]
    lines = pd.concat([carry, alloc[alloc.scored]]).copy()
    lines["due_day"] = ((lines.build_date - as_of).dt.days).clip(lower=0)
    lines = lines.sort_values(["scored", "due_day", "build_date", "plan_line_id"]).reset_index(drop=True)
    lines["unit_price"] = [t.so_price.get((s, f), np.nan) for s, f in zip(lines.so_id, lines.fg_code)]
    lines["price_missing"] = lines.unit_price.isna()
    lines["unit_price"] = lines.unit_price.fillna(0)

    # Shared free-stock parts (screws, labels, ...) have no POs and are topped up every week
    # (pool never below ~20,000 in 12 snapshots), so they never limit a build. They are left
    # out of the simulation and listed as 'shared stock' in explanations.
    bom = {fg: {rm: q for rm, q in zip(g.rm_code, g.qty_per_fg) if rm not in t.free_rms}
           for fg, g in t.bom.groupby("fg_code")}
    pending = set(zip(t.bom[t.bom.bom_status == "pending"].fg_code, t.bom[t.bom.bom_status == "pending"].rm_code))
    pegged, missing_stock_rows, snap_date = stock_as_of(t, as_of)

    # Free stock goes to lines in date order, across all orders.
    stock = {so: {} for so in so_ids}
    for (so, rm), q in pegged.items():
        if so in stock:
            stock[so][rm] = q
    stock0 = {so: dict(d) for so, d in stock.items()}

    units = supply_units(t, as_of, so_ids, sup, cfg, rng, overrides)
    units_by_so: dict[str, list[Unit]] = {}
    for u in units:
        units_by_so.setdefault(u.so_id, []).append(u)

    n = cfg.n_sims
    res_end, res_due, part_rows, blocker = {}, {}, [], {}
    sims = {}
    for so, g in lines.groupby("so_id", sort=False):
        g = g.sort_values(["scored", "due_day", "build_date", "plan_line_id"])
        out = simulate_order(g, bom, stock[so], units_by_so.get(so, []), n, end_day)
        sims[so] = (g, out)
        for ln, (f_end, f_due, r_end) in zip(g.itertuples(), out):
            res_end[ln.plan_line_id] = f_end.mean()
            res_due[ln.plan_line_id] = f_due.mean()
            if not r_end:
                continue
            mat = np.vstack([r_end[rm] for rm in r_end])
            binding = np.argmin(mat, axis=0)
            lost = (1 - f_end) * ln.remaining * ln.unit_price
            for i, rm in enumerate(r_end):
                short = (r_end[rm] < 1 - 1e-9)
                held = (lost * (binding == i)).mean()
                part_rows.append({
                    "plan_line_id": ln.plan_line_id, "so_id": so, "fg_code": ln.fg_code, "rm_code": rm,
                    "need": bom[ln.fg_code][rm] * ln.remaining,
                    "p_short": float(short.mean()), "p_blocker": float(((binding == i) & (f_end < 1)).mean()),
                    "value_held": float(held) if ln.scored else 0.0, "bom_pending": (ln.fg_code, rm) in pending,
                })
                if ln.scored and held > 0:
                    b = blocker.setdefault((so, rm), {"value_held": 0.0, "lines": set()})
                    b["value_held"] += held
                    b["lines"].add(ln.plan_line_id)

    lines["p_end"] = lines.plan_line_id.map(res_end).fillna(1.0)
    lines["p_due"] = lines.plan_line_id.map(res_due).fillna(1.0)
    lines.loc[lines.remaining <= 0, ["p_end", "p_due"]] = 1.0
    lines["planned_value"] = lines.planned_qty * lines.unit_price
    lines["built_value"] = lines.built_qty * lines.unit_price
    lines["expected_qty"] = lines.built_qty + lines.remaining * lines.p_end
    lines["expected_value"] = lines.expected_qty * lines.unit_price
    lines["readiness"] = np.where(lines.planned_qty > 0, lines.expected_qty / lines.planned_qty, 1.0)
    lines["value_at_risk"] = lines.planned_value - lines.expected_value
    parts = pd.DataFrame(part_rows)

    supply = _supply_table(t, lines, bom, stock0, units, end_day, as_of, missing_stock_rows)
    blockers = _blockers(t, blocker, supply, units, pending, lines)
    r = Run(as_of=as_of, month=month, cfg=cfg, lines=lines, parts=parts, supply=supply, units=units,
            blockers=blockers, sup=sup, cancelled=cancelled,
            meta={"snapshot_used": str(snap_date.date()), "end_day": end_day})
    if chase_gain and not blockers.empty:
        _marginal_gains(r, t, bom, stock, units_by_so, sims, n, end_day)
    return r


# --------------------------------------------------------------------------- explanation & chase

def _supply_table(t, lines, bom, stock0, units, end_day, as_of, missing=frozenset()):
    need = {}
    first_need = {}
    for ln in lines.itertuples():
        for rm, q in bom.get(ln.fg_code, {}).items():
            k = (ln.so_id, rm)
            need[k] = need.get(k, 0) + q * max(ln.remaining, 0)
            first_need[k] = min(first_need.get(k, 10**6), ln.due_day) if ln.remaining > 0 else first_need.get(k, 10**6)
    rows = []
    by = {}
    for u in units:
        by.setdefault((u.so_id, u.rm_code), []).append(u)
    for k, q in need.items():
        us = by.get(k, [])
        incoming = sum(u.qty for u in us)
        p_in_time = None
        if us:
            arr_all = np.vstack([u.arrivals for u in us])
            p_in_time = float((arr_all.max(axis=0) <= end_day).mean())
        rows.append({
            "so_id": k[0], "rm_code": k[1], "need": q, "stock": stock0.get(k[0], {}).get(k[1], 0.0),
            "incoming": incoming, "n_sources": len(us),
            "gap_if_all_arrive": max(q - stock0.get(k[0], {}).get(k[1], 0.0) - incoming, 0.0),
            "first_need_day": first_need.get(k, None), "p_all_incoming_by_month_end": p_in_time,
            "stock_record_missing": k in missing,
        })
    return pd.DataFrame(rows)


def unit_view(u: Unit, as_of: pd.Timestamp, end_day: int, need_day: int | None = None) -> dict:
    arr = u.arrivals
    med = int(np.median(arr))
    return {
        "source": u.kind, "po_id": u.po_id, "po_line_id": u.po_line_id, "vendor_id": u.vendor_id,
        "buyer_id": u.buyer_id, "qty": round(float(u.qty), 1),
        "promised_date": None if u.promised is None else str(u.promised.date()),
        "expected_date": str((as_of + pd.Timedelta(days=med)).date()) if med < 400 else None,
        "p_by_month_end": float((arr <= end_day).mean()),
        "p_by_need_date": None if need_day is None else float((arr <= need_day).mean()),
    }


def _blockers(t, blocker, supply, units, pending, lines):
    if not blocker:
        return pd.DataFrame(columns=["so_id", "rm_code", "value_held"])
    sup_idx = supply.set_index(["so_id", "rm_code"])
    by = {}
    for u in units:
        by.setdefault((u.so_id, u.rm_code), []).append(u)
    head_id, head = person(t, "Purchase head")
    npd_id, npd = person(t, "NPD head")
    iqc_id, iqc = person(t, "IQC inspector")
    names = t.people.set_index("person_id")["name"].to_dict()
    vend = t.vendors.set_index("vendor_id")["name"].to_dict()
    pname = t.products.set_index("product_code")["name"].to_dict()
    fg_of = lines.groupby("so_id").fg_code.apply(set).to_dict()
    past_pos = t.po_lines_full
    rows = []
    for (so, rm), b in blocker.items():
        us = by.get((so, rm), [])
        s = sup_idx.loc[(so, rm)] if (so, rm) in sup_idx.index else None
        gap = float(s.gap_if_all_arrive) if s is not None else 0.0
        bom_pend = any((fg, rm) in pending for fg in fg_of.get(so, ()))
        qc_u = [u for u in us if u.kind == "in_qc"]
        draft = [u for u in us if u.kind == "po_draft"]
        open_ = [u for u in us if u.kind == "po_open"]
        if bom_pend and not us:
            action, stage, owner_id, owner = "Approve the BOM so a PO can be raised", "BOM not approved", npd_id, npd
        elif qc_u and not open_ and not draft:
            action, stage, owner_id, owner = "Clear the quality check", "In quality check", iqc_id, iqc
        elif draft:
            u = draft[0]
            action, stage, owner_id, owner = f"Approve {u.po_id}", "PO awaiting approval", head_id, head
        elif open_:
            u = sorted(open_, key=lambda x: -x.qty)[0]
            action = f"Chase {vend.get(u.vendor_id, u.vendor_id)} for {u.po_id}"
            stage, owner_id, owner = "PO with supplier", u.buyer_id, names.get(u.buyer_id, u.buyer_id)
        else:
            prev = past_pos[(past_pos.so_id == so) & (past_pos.rm_code == rm)]
            if len(prev):
                bid = prev.sort_values("created_at").buyer_id.iloc[-1]
                action, stage = f"Re-order {gap:,.0f} (received short or rejected)", "Received, short"
                owner_id, owner = bid, names.get(bid, bid)
            else:
                action, stage, owner_id, owner = f"Raise a PO for {gap:,.0f}", "PO not raised", head_id, head
        if gap > 0.5 and stage in ("PO with supplier", "PO awaiting approval", "In quality check"):
            action += f", and order {gap:,.0f} more (open POs don't cover it)"
        main = (qc_u or draft or open_ or [None])[0]
        rows.append({
            "so_id": so, "rm_code": rm, "rm_name": pname.get(rm, rm), "value_held": b["value_held"],
            "lines_affected": len(b["lines"]), "action": action, "stage": stage,
            "owner_id": owner_id, "owner": owner,
            "po_id": main.po_id if main else None,
            "vendor": vend.get(main.vendor_id) if main and main.vendor_id else None,
            "gap_if_all_arrive": gap,
            "need": float(s.need) if s is not None else None, "stock": float(s.stock) if s is not None else None,
            "incoming": float(s.incoming) if s is not None else None,
        })
    return pd.DataFrame(rows).sort_values("value_held", ascending=False).reset_index(drop=True)


def _marginal_gains(r: Run, t, bom, stock, units_by_so, sims, n, end_day):
    """For every blocker: how much expected value comes back if this part were here today?
    Each one re-simulates only its own order, so doing all of them is cheap (~0.1 s a month)."""
    gains = []
    for row in r.blockers.itertuples():
        g, out = sims[row.so_id]
        base = sum(f.mean() * ln.remaining * ln.unit_price for ln, (f, _, _) in zip(g.itertuples(), out) if ln.scored)
        extra = {row.rm_code: Unit("fix", row.so_id, row.rm_code, float(row.need or 0) + 1e9, "whatif",
                                   arrivals=np.zeros(n))}
        out2 = simulate_order(g, bom, stock[row.so_id], units_by_so.get(row.so_id, []), n, end_day, extra=extra)
        new = sum(f.mean() * ln.remaining * ln.unit_price for ln, (f, _, _) in zip(g.itertuples(), out2) if ln.scored)
        gains.append(max(new - base, 0.0))
    r.blockers["value_unlocked"] = gains
    total = r.lines[r.lines.scored].planned_value.sum()
    r.blockers["score_gain_pts"] = r.blockers.value_unlocked / total * 100 if total else 0
