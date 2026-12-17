import { useState } from "react";
import { get, Line, Source, Summary } from "../api";
import { Go, Route } from "../App";
import { Bar, Flags, Loading, StatusPill, useData } from "../components/Bits";
import { day, inr, monthName, num, pct, STATUS_COLOR } from "../fmt";

/** Drill-down: month → day / order / product → plan line → parts → PO → supplier. */
export default function Explore({ route, go }: { route: Route; go: Go }) {
  const p = { as_of: route.asOf, month: route.month };
  const { data: s, error } = useData(() => get<Summary>("summary", p), [route.asOf, route.month]);
  if (!s) return <Loading error={error} />;
  const { kind, id } = route;

  if (kind === "line" && id) return <LineView route={route} go={go} s={s} id={id} />;

  let lines: Line[] = s.lines;
  let title = `All plan lines, ${monthName(s.month)}`;
  let crumbs: [string, Partial<Route> | null][] = [[monthName(s.month), { page: "overview" }]];
  let header: React.ReactNode = null;
  if (kind === "day" && id) {
    lines = s.lines.filter((l) => l.date === id);
    title = day(id, true);
    crumbs.push([title, null]);
    const d = s.days.find((x) => x.date === id);
    if (d) header = <Kpis planned={d.planned_value} expected={d.expected_value} score={d.score} n={d.lines} extra={id < s.as_of ? "This day has passed: unbuilt quantity can still be caught up before month end." : undefined} />;
  } else if (kind === "order" && id) {
    lines = s.lines.filter((l) => l.so_id === id);
    const o = s.orders.find((x) => x.so_id === id);
    title = `Order ${id}${o ? " · " + o.customer : ""}`;
    crumbs.push([title, null]);
    if (o) header = <Kpis planned={o.planned_value} expected={o.expected_value} score={o.score} n={o.lines} extra={`Customer due date ${day(o.due_date)}.`} />;
  } else if (kind === "product" && id) {
    lines = s.lines.filter((l) => l.fg_code === id);
    const pr = s.products.find((x) => x.fg_code === id);
    title = `${pr?.name || id}`;
    crumbs.push([title, null]);
    if (pr) header = <Kpis planned={pr.planned_value} expected={pr.expected_value} score={pr.score} n={pr.lines} />;
  } else if (kind === "status" && id) {
    lines = s.lines.filter((l) => l.status === id);
    title = `${id} lines`;
    crumbs.push([title, null]);
  }

  return (
    <>
      <Crumbs crumbs={crumbs} go={go} />
      <h1>{title}</h1>
      {header}
      {!kind && <Index s={s} go={go} />}
      <div className="card mt">
        <h2>Plan lines <span className="muted small">({lines.length}) · click a line to see the parts behind it</span></h2>
        <LinesTable lines={lines} go={go} hideDate={kind === "day"} />
      </div>
    </>
  );
}

function Kpis({ planned, expected, score, n, extra }: { planned: number; expected: number; score: number; n: number; extra?: string }) {
  return (
    <>
      <div className="grid g4 mt">
        <div className="tile"><small>Readiness</small><strong>{pct(score)}</strong></div>
        <div className="tile"><small>Planned</small><strong>{inr(planned)}</strong><span className="sub">{n} lines</span></div>
        <div className="tile"><small>Expected to be built</small><strong>{inr(expected)}</strong></div>
        <div className="tile"><small>At risk</small><strong style={{ color: "var(--bad)" }}>{inr(planned - expected)}</strong></div>
      </div>
      {extra && <p className="note mt">{extra}</p>}
    </>
  );
}

function Crumbs({ crumbs, go }: { crumbs: [string, Partial<Route> | null][]; go: Go }) {
  return (
    <div className="crumbs">
      {crumbs.map(([label, r], i) => (
        <span key={i} className="row" style={{ gap: 6 }}>
          {i > 0 && <span className="sep">›</span>}
          {r ? <a onClick={() => go(r)}>{label}</a> : <span>{label}</span>}
        </span>
      ))}
    </div>
  );
}

function Index({ s, go }: { s: Summary; go: Go }) {
  const [tab, setTab] = useState<"orders" | "products" | "customers" | "days">("orders");
  const rows: any[] = { orders: s.orders, products: s.products, customers: s.customers, days: s.days }[tab];
  const label = (r: any) => tab === "orders" ? `${r.so_id} · ${r.customer}` : tab === "products" ? r.name : tab === "customers" ? r.customer : day(r.date, true);
  const open = (r: any) => tab === "orders" ? go({ page: "explore", kind: "order", id: r.so_id })
    : tab === "products" ? go({ page: "explore", kind: "product", id: r.fg_code })
    : tab === "days" ? go({ page: "explore", kind: "day", id: r.date }) : null;
  const total = rows.reduce((a, r) => a + r.planned_value, 0);
  const totalE = rows.reduce((a, r) => a + r.expected_value, 0);
  return (
    <div className="card mt">
      <div className="chips">
        {(["orders", "products", "customers", "days"] as const).map((t) => (
          <button key={t} className={`chip ${tab === t ? "on" : ""}`} onClick={() => setTab(t)}>By {t.slice(0, -1)}</button>
        ))}
      </div>
      <table className="mt">
        <thead><tr><th>{tab.slice(0, -1)}</th><th className="num">Lines</th><th className="num">Planned</th><th className="num">Expected</th><th className="num">At risk</th><th>Readiness</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={label(r)} className={tab !== "customers" ? "click" : ""} onClick={() => open(r)}>
              <td><b>{label(r)}</b></td>
              <td className="num">{r.lines}</td>
              <td className="num">{inr(r.planned_value)}</td>
              <td className="num">{inr(r.expected_value)}</td>
              <td className="num"><b>{inr(r.value_at_risk)}</b></td>
              <td style={{ width: 160 }}><div className="row" style={{ gap: 8, flexWrap: "nowrap" }}><Bar value={r.score} /><span className="small">{pct(r.score)}</span></div></td>
            </tr>
          ))}
          <tr><td><b>Total</b></td><td /><td className="num"><b>{inr(total)}</b></td><td className="num"><b>{inr(totalE)}</b></td><td className="num"><b>{inr(total - totalE)}</b></td><td>{pct(totalE / total)}</td></tr>
        </tbody>
      </table>
    </div>
  );
}

export function LinesTable({ lines, go, hideDate }: { lines: Line[]; go: Go; hideDate?: boolean }) {
  return (
    <table>
      <thead>
        <tr>
          {!hideDate && <th>Build day</th>}<th>Order</th><th>Product</th><th className="num">Built / planned</th>
          <th>Readiness</th><th>Status</th><th>Holding it back</th><th className="num">At risk</th>
        </tr>
      </thead>
      <tbody>
        {lines.map((l) => (
          <tr key={l.plan_line_id} className="click" onClick={() => go({ page: "explore", kind: "line", id: l.plan_line_id })}>
            {!hideDate && <td>{day(l.date, true)}</td>}
            <td><span className="mono">{l.so_id}</span><div className="small muted">{l.customer}</div></td>
            <td>{l.fg_name}<div><Flags flags={l.flags} /></div></td>
            <td className="num">{num(l.built_qty)} / {num(l.planned_qty)}</td>
            <td style={{ width: 140 }}><div className="row" style={{ gap: 8, flexWrap: "nowrap" }}><Bar value={l.readiness} color={STATUS_COLOR[l.status]} /><span className="small">{pct(l.readiness)}</span></div></td>
            <td><StatusPill status={l.status} /></td>
            <td className="small">{l.blocker_name ? <>{l.blocker_name}<div className="muted">short in {pct(l.blocker_p)} of runs</div></> : <span className="muted">–</span>}</td>
            <td className="num">{inr(l.value_at_risk)}</td>
          </tr>
        ))}
        {!lines.length && <tr><td colSpan={8} className="muted">No plan lines.</td></tr>}
      </tbody>
    </table>
  );
}

const SOURCE_LABEL: Record<string, string> = {
  po_open: "PO with supplier",
  po_draft: "PO awaiting approval",
  in_qc: "Received, in quality check",
  whatif: "What-if",
};

function LineView({ route, go, s, id }: { route: Route; go: Go; s: Summary; id: string }) {
  const { data: d, error } = useData(() => get<any>(`line/${id}`, { as_of: route.asOf, month: route.month }), [id, route.asOf, route.month]);
  if (!d) return <Loading error={error} />;
  const line = s.lines.find((l) => l.plan_line_id === id);
  return (
    <>
      <Crumbs go={go} crumbs={[
        [monthName(s.month), { page: "overview" }],
        [day(d.date, true), { page: "explore", kind: "day", id: d.date }],
        [`${d.so_id} · ${d.customer}`, { page: "explore", kind: "order", id: d.so_id }],
        [d.fg_name, null],
      ]} />
      <div className="row" style={{ alignItems: "baseline" }}>
        <h1>{d.fg_name}</h1><StatusPill status={d.status} />
        <span className="muted mono">{d.plan_line_id}</span>
      </div>
      <p className="muted" style={{ marginTop: 0 }}>
        {num(d.planned_qty)} planned for {day(d.date, true)} · {num(d.built_qty)} built so far ·
        expected {num(d.expected_qty)} by month end · ready on the day itself: {pct(d.p_due)}
      </p>
      {line && line.flags.length > 0 && <p><Flags flags={line.flags} /></p>}
      <div className="grid g4">
        <div className="tile"><small>Readiness</small><strong>{pct(d.readiness)}</strong></div>
        <div className="tile"><small>Planned</small><strong>{inr(d.planned_value)}</strong></div>
        <div className="tile"><small>Expected to be built</small><strong>{inr(d.expected_value)}</strong></div>
        <div className="tile"><small>At risk</small><strong style={{ color: "var(--bad)" }}>{inr(d.planned_value - d.expected_value)}</strong></div>
      </div>

      <div className="card mt">
        <h2>Parts for this line</h2>
        <p className="muted small" style={{ marginTop: -6 }}>
          Sorted by how often each part is the one that stops the build. Stock and open POs are the order's, shared by its lines in date order.
        </p>
        <table>
          <thead><tr><th>Part</th><th className="num">Needed</th><th className="num">Order stock</th><th className="num">Coming</th><th title="Share of simulated months in which this part cannot cover the whole line">Chance it falls short</th><th>Supply</th></tr></thead>
          <tbody>
            {d.parts.map((p: any) => (
              <tr key={p.rm_code}>
                <td><b>{p.rm_name}</b><div className="small muted mono">{p.rm_code}</div>
                  {p.bom_pending && <span className="tag">BOM not approved</span>}
                  {p.stock_record_missing && <span className="tag" title="No row in the stock snapshot; stock = passed QC minus used in builds">Stock record missing (estimated)</span>}
                  {p.gap_if_all_arrive > 0.5 && <span className="tag">Short {num(p.gap_if_all_arrive)} even if every PO arrives</span>}
                </td>
                <td className="num">{num(p.need_this_line)}<div className="small muted">order: {num(p.order_need_total)}</div></td>
                <td className="num">{num(p.order_stock)}</td>
                <td className="num">{num(p.order_incoming)}</td>
                <td style={{ width: 130 }}>
                  <div className="row" style={{ gap: 8, flexWrap: "nowrap" }}><Bar value={p.p_short} color={p.p_short > 0.5 ? "var(--bad)" : p.p_short > 0.1 ? "var(--warn)" : "var(--ok)"} /><span className="small">{pct(p.p_short)}</span></div>
                </td>
                <td className="small">
                  {p.sources.length === 0 && (p.p_short > 0.01 ? <b style={{ color: "var(--bad)" }}>No PO raised</b> : <span className="muted">In stock</span>)}
                  {p.sources.map((src: Source, i: number) => <SourceRow key={i} src={src} />)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {d.shared_stock_parts.length > 0 && (
          <p className="note mt">
            Shared stock, never limiting ({d.shared_stock_parts.map((x: any) => x.rm_name).join(", ")}): refilled every week outside POs, pool never below ~20,000.
          </p>
        )}
      </div>
    </>
  );
}

function SourceRow({ src }: { src: Source }) {
  const [open, setOpen] = useState(false);
  return (
    <div style={{ marginBottom: 6 }}>
      <a onClick={() => setOpen(!open)}>
        <b>{src.po_id}</b> · {SOURCE_LABEL[src.source]} · {num(src.qty)}
      </a>
      <div className="muted">
        {src.vendor} · promised {day(src.promised_date)} · likely {day(src.expected_date)} ·{" "}
        <b style={{ color: src.p_by_month_end < 0.5 ? "var(--bad)" : "inherit" }}>{pct(src.p_by_month_end)} by month end</b>
      </div>
      {open && (
        <div className="note" style={{ marginTop: 4 }}>
          <b>{src.vendor}</b>{src.buyer && <> · buyer {src.buyer}</>}<br />
          {src.vendor_median_delay_days != null && <>Usually usable <b>{src.vendor_median_delay_days} days</b> after the promised date. </>}
          {src.vendor_on_time_share != null && <>On time {pct(src.vendor_on_time_share)} of the time. </>}
          {src.vendor_reject_rate != null && <>Rejected at quality check: {pct(src.vendor_reject_rate, 1)}.</>}
          {src.p_by_need_date != null && <><br />Chance it is usable by this line's build day: {pct(src.p_by_need_date)}.</>}
        </div>
      )}
    </div>
  );
}
