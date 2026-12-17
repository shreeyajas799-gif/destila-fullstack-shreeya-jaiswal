"""How late suppliers really are, learned only from data known on the as-of date.

Delay ("slip") = day the part passed quality check - promised date, per unit received.
Units still open on the as-of date are 'censored': we know they are at least
(as_of - promised) days late, not how late. A Kaplan-Meier estimate uses them;
a plain average of delivered units would make recent months look on time,
because the late ones have not arrived yet.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

GRID = np.arange(-30, 241)        # slip days we model
SHRINK = 10.0                     # receipts needed before a supplier's own history outweighs its lane's
STUCK_MEAN_DAYS = 21.0            # extra wait when a PO is later than anything seen before


def km_cdf(times: np.ndarray, weights: np.ndarray, events: np.ndarray, grid=GRID) -> np.ndarray:
    """Weighted Kaplan-Meier. Returns F(t) = P(slip <= t) on the grid.

    F may stay below 1 at the end: that mass is 'did not arrive within anything we have seen'.
    """
    if len(times) == 0:
        return np.zeros(len(grid))
    times = np.clip(np.asarray(times, float), grid[0], grid[-1])
    order = np.argsort(times)
    times, weights, events = times[order], np.asarray(weights, float)[order], np.asarray(events, bool)[order]
    at_risk = weights.sum()
    surv = 1.0
    S = np.ones(len(grid))
    uniq = np.unique(times)
    pos = 0
    for u in uniq:
        mask = times == u
        d = weights[mask & events].sum()
        n = at_risk
        if n > 0 and d > 0:
            surv *= (1 - d / n)
        at_risk -= weights[mask].sum()
        S[grid >= u] = surv
        pos += mask.sum()
    return 1 - S


def naive_cdf(times: np.ndarray, weights: np.ndarray, grid=GRID) -> np.ndarray:
    if len(times) == 0:
        return np.zeros(len(grid))
    times = np.clip(np.asarray(times, float), grid[0], grid[-1])
    w = np.asarray(weights, float)
    return np.array([(w * (times <= g)).sum() for g in grid]) / w.sum()


@dataclass
class SupplierModel:
    cdf: dict            # vendor_id -> F on GRID (blended with lane)
    stats: pd.DataFrame  # vendor_id -> median_slip, on_time_share, reject_rate, n
    approval_hours: np.ndarray
    lead_days: dict      # vendor_id -> median (promised - created) days

    def F(self, vendor_id) -> np.ndarray:
        return self.cdf.get(vendor_id, self.cdf["__all__"])

    def quantile(self, vendor_id, u: np.ndarray) -> np.ndarray:
        """Inverse CDF. u beyond the curve -> 'stuck': last seen delay + exponential wait."""
        F = self.F(vendor_id)
        idx = np.searchsorted(F, u, side="left")
        out = np.empty(len(u))
        inside = idx < len(GRID)
        out[inside] = GRID[idx[inside]]
        if (~inside).any():
            last = GRID[np.argmax(F >= F[-1] - 1e-12)]  # last day the curve still rose
            frac = (u[~inside] - F[-1]) / max(1 - F[-1], 1e-9)
            out[~inside] = last - STUCK_MEAN_DAYS * np.log(np.clip(1 - frac, 1e-6, 1))
        return out


def fit(t, as_of: pd.Timestamp, censoring: bool = True) -> SupplierModel:
    pol = t.po_lines_full
    pol = pol[(pol.created_at < as_of) & (pol.approved_at < as_of) & (pol.promised_date < as_of)]
    rc = t.receipts_full
    rc = rc[rc.grn_date < as_of]
    # Event time: quality pass date if known by as_of, else GRN + 2 days (typical QC time).
    use = rc.usable_date.where(rc.usable_date < as_of, rc.grn_date + pd.Timedelta(days=2))
    rc = rc.assign(use=use).merge(pol[["po_line_id", "promised_date", "lane"]], on="po_line_id")
    ev = pd.DataFrame({
        "vendor_id": rc.vendor_id, "lane": rc.lane,
        "time": (rc.use - rc.promised_date).dt.days, "w": rc.qty, "event": True,
    })
    rec = rc.groupby("po_line_id").qty.sum()
    open_ = pol.set_index("po_line_id").join(rec.rename("rec")).fillna({"rec": 0})
    open_["open"] = (open_.qty - open_.rec).clip(lower=0)
    open_ = open_[open_.open > 0]
    cen = pd.DataFrame({
        "vendor_id": open_.vendor_id, "lane": open_.lane,
        "time": (as_of - open_.promised_date).dt.days, "w": open_.open, "event": False,
    })
    obs = pd.concat([ev, cen]) if censoring else ev

    def curve(df):
        if censoring:
            return km_cdf(df.time.values, df.w.values, df.event.values)
        return naive_cdf(df.time.values, df.w.values)

    cdf = {"__all__": curve(obs)}
    lane_cdf = {lane: curve(g) for lane, g in obs.groupby("lane")}
    for v, g in obs.groupby("vendor_id"):
        n = g.event.sum()
        w = n / (n + SHRINK)
        lane = g.lane.iloc[0]
        cdf[v] = w * curve(g) + (1 - w) * lane_cdf.get(lane, cdf["__all__"])
        cdf[v] = np.maximum.accumulate(cdf[v])

    qc = rc.dropna(subset=["qty_passed"])
    qc = qc[qc.usable_date < as_of]
    stats = []
    for v, g in ev.groupby("vendor_id"):
        stats.append({"vendor_id": v, "n_deliveries": int(len(g)),
                      "median_slip": float(np.median(np.repeat(g.time.values, 1))),
                      "on_time_share": float((g.w * (g.time <= 0)).sum() / g.w.sum())})
    stats = pd.DataFrame(stats).set_index("vendor_id") if stats else pd.DataFrame(
        columns=["n_deliveries", "median_slip", "on_time_share"])
    rej = qc.groupby("vendor_id").apply(lambda g: g.qty_rejected.sum() / max(g.qty.sum(), 1), include_groups=False)
    stats["reject_rate"] = rej.reindex(stats.index).fillna(0.0)
    # Rejections are lumpy: most deliveries have none, a few lose a chunk.
    qc = qc.assign(rej_share=qc.qty_rejected / qc.qty.clip(lower=1))
    hit = qc.groupby("vendor_id").rej_share.apply(lambda s: (s > 0).mean())
    size = qc[qc.rej_share > 0].groupby("vendor_id").rej_share.mean()
    stats["reject_chance"] = hit.reindex(stats.index).fillna((qc.rej_share > 0).mean())
    stats["reject_size"] = size.reindex(stats.index).fillna(qc[qc.rej_share > 0].rej_share.mean())
    # Kaplan-Meier median per vendor (honest about open POs).
    stats["km_median_slip"] = [float(GRID[min(np.searchsorted(cdf[v], 0.5), len(GRID) - 1)]) for v in stats.index]

    po = t.purchase_orders
    po = po[(po.created_at < as_of) & (po.approved_at < as_of)]
    appr = ((po.approved_at - po.created_at).dt.total_seconds() / 86400).values
    lead = pol.assign(lead=(pol.promised_date - pol.created_at.dt.normalize()).dt.days).groupby("vendor_id").lead.median()
    return SupplierModel(cdf=cdf, stats=stats, approval_hours=np.sort(appr), lead_days=lead.to_dict())


def sample_approval_wait(appr_days: np.ndarray, waited: float, u: np.ndarray) -> np.ndarray:
    """Remaining days until approval, given it has already waited `waited` days."""
    longer = appr_days[appr_days > waited]
    if len(longer) < 5:   # waiting longer than almost every PO before: treat as stuck
        return -14.0 * np.log(np.clip(1 - u, 1e-6, 1))
    return np.quantile(longer, u) - waited
