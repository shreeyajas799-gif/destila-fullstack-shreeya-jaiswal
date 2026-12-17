import { useEffect, useMemo, useState } from "react";
import { get, Kpi, post } from "../api";
import { Go, Route } from "../App";
import { Loading, useData } from "../components/Bits";
import { day, inr, monthName, num, pct } from "../fmt";

interface Opt {
  po_id: string; po_line_id: string; so_id: string; rm_code: string; rm_name: string; vendor: string;
  qty: number; promised_date: string; expected_date: string; p_by_month_end: number; value_held: number; source: string;
}
interface Change { type: "po_line_arrives" | "po_date_moves"; po_line_id?: string; po_id?: string; date: string; label: string }

function addDays(iso: string, n: number) {
  const d = new Date(iso + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export default function WhatIf({ route, go }: { route: Route; go: Go }) {
  const { data: opts, error } = useData(() => get<Opt[]>("whatif/options", { as_of: route.asOf, month: route.month }), [route.asOf, route.month]);
  const [changes, setChanges] = useState<Change[]>([]);
  const [pick, setPick] = useState<string>("");
  const [kind, setKind] = useState<"po_line_arrives" | "po_date_moves">("po_line_arrives");
  const [date, setDate] = useState(addDays(route.asOf, 1));
  const [q, setQ] = useState("");
  const [res, setRes] = useState<{ before: Kpi; after: Kpi; changed_lines: any[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  // Arriving from the chase list with a PO line prefilled.
  useEffect(() => {
    if (route.extra && opts) {
      const o = opts.find((x) => x.po_line_id === route.extra);
      if (o) {
        setChanges([{ type: "po_line_arrives", po_line_id: o.po_line_id, date: addDays(route.asOf, 1), label: `${o.po_id} (${o.rm_name}) arrives ${day(addDays(route.asOf, 1))}` }]);
      }
    }
  }, [route.extra, opts]);

  useEffect(() => {
    if (!changes.length) { setRes(null); return; }
    setBusy(true); setErr(null);
    post("whatif", { as_of: route.asOf, month: route.month, overrides: changes.map(({ label, ...c }) => c) })
      .then(setRes, (e) => setErr(String(e.message || e)))
      .finally(() => setBusy(false));
  }, [changes, route.asOf, route.month]);

  const filtered = useMemo(() => (opts || []).filter((o) =>
    !q || `${o.po_id} ${o.rm_name} ${o.vendor} ${o.so_id}`.toLowerCase().includes(q.toLowerCase())).slice(0, 200), [opts, q]);
  if (!opts) return <Loading error={error} />;

  const add = () => {
    const o = opts.find((x) => x.po_line_id === pick);
    if (!o) return;
    const c: Change = kind === "po_line_arrives"
      ? { type: kind, po_line_id: o.po_line_id, date, label: `${o.po_id} (${o.rm_name}, ${o.so_id}) is usable on ${day(date)}` }
      : { type: kind, po_id: o.po_id, date, label: `${o.po_id} promised date moves to ${day(date)} (${o.vendor})` };
    setChanges([...changes.filter((x) => x.label !== c.label), c]);
  };
  const delta = res ? res.after.expected_value - res.before.expected_value : 0;

  return (
    <>
      <h1>What-if · {monthName(route.month)}</h1>
      <p className="muted" style={{ marginTop: 0 }}>Pick a PO, say when it arrives (or move its promised date), and see the score change. Same random runs before and after, so the difference is only your change.</p>
      <div className="grid g2">
        <div className="card">
          <h2>1. Change something</h2>
          <input className="f" style={{ width: "100%" }} placeholder="Search PO, part, supplier or order…" value={q} onChange={(e) => setQ(e.target.value)} />
          <select className="f mt" size={8} style={{ width: "100%" }} value={pick} onChange={(e) => setPick(e.target.value)}>
            {filtered.map((o) => (
              <option key={o.po_line_id + o.source} value={o.po_line_id}>
                {o.po_id} · {o.rm_name} · {o.so_id} · {o.vendor} · likely {day(o.expected_date)} · {pct(o.p_by_month_end)} by month end{o.value_held > 0 ? ` · holds ${inr(o.value_held, 1)}` : ""}
              </option>
            ))}
          </select>
          <div className="row mt">
            <select className="f" value={kind} onChange={(e) => setKind(e.target.value as any)}>
              <option value="po_line_arrives">Part is usable on</option>
              <option value="po_date_moves">Supplier's promised date becomes</option>
            </select>
            <input className="f" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
            <button className="btn" disabled={!pick} onClick={add}>Add</button>
          </div>
          {changes.length > 0 && (
            <div className="mt">
              <h3>Your scenario</h3>
              {changes.map((c) => (
                <div key={c.label} className="row" style={{ justifyContent: "space-between", padding: "6px 0", borderBottom: "1px solid var(--s3)" }}>
                  <span>{c.label}</span>
                  <a onClick={() => setChanges(changes.filter((x) => x !== c))}>remove</a>
                </div>
              ))}
              <button className="btn ghost mt" onClick={() => setChanges([])}>Clear all</button>
            </div>
          )}
        </div>
        <div className="card">
          <h2>2. What changes</h2>
          {!changes.length && <p className="muted">Add a change on the left. Tip: the chase list has a "What if it comes tomorrow?" button on each row.</p>}
          {busy && <p className="muted">Re-running the month…</p>}
          {err && <div className="err">{err}</div>}
          {res && !busy && (
            <>
              <div className="grid g2">
                <div className="tile"><small>Readiness before</small><strong>{pct(res.before.score, 1)}</strong><span className="sub">{inr(res.before.expected_value)}</span></div>
                <div className="tile" style={{ boxShadow: "0 0 0 2px var(--brand)" }}><small>Readiness after</small><strong>{pct(res.after.score, 1)}</strong><span className="sub">{inr(res.after.expected_value)}</span></div>
              </div>
              <p style={{ fontSize: 20 }} className="mt">
                {delta >= 0 ? "Brings back " : "Loses "}<b>{inr(Math.abs(delta))}</b> ({delta >= 0 ? "+" : "−"}{(Math.abs(res.after.score - res.before.score) * 100).toFixed(1)} pts).
              </p>
              {res.changed_lines.length === 0 && <p className="muted">No plan line changes: another part still blocks these lines, or the part was already on time.</p>}
              {res.changed_lines.length > 0 && (
                <table>
                  <thead><tr><th>Line</th><th>Product</th><th className="num">Before</th><th className="num">After</th><th className="num">Value</th></tr></thead>
                  <tbody>
                    {res.changed_lines.map((l) => (
                      <tr key={l.plan_line_id} className="click" onClick={() => go({ page: "explore", kind: "line", id: l.plan_line_id })}>
                        <td>{day(l.date)} · <span className="mono">{l.so_id}</span></td><td>{l.fg_name}</td>
                        <td className="num">{pct(l.readiness_before)}</td><td className="num"><b>{pct(l.readiness_after)}</b></td>
                        <td className="num">{inr(l.value_change)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </>
          )}
        </div>
      </div>
    </>
  );
}
