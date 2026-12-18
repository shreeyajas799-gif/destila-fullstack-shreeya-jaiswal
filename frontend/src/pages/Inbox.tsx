import { useMemo, useState } from "react";
import { get } from "../api";
import { Go, Route } from "../App";
import { Bar, Loading, useData } from "../components/Bits";
import { day, inr, num } from "../fmt";

interface Row {
  row_id: number; customer: string; so_id: string; so_due_date: string; so_value: number; fg_code: string; fg_name: string;
  build_date: string; planned_qty: number; value_at_risk: number; value_estimated: boolean; rm_code: string; rm_name: string;
  qty_needed: number; qty_usable: number; stage: string; owner: string; days_in_stage: number; root_cause: string;
  severity: "Critical" | "Warning" | "Watch"; vendor: string | null; po_id: string | null;
}

const STAGES = ["BOM not approved", "PO not raised", "PO awaiting approval", "PO raised (with supplier)", "Partly received", "In quality check", "Received, short"];
const SEV_RANK = { Critical: 0, Warning: 1, Watch: 2 } as const;
const productKey = (r: Row) => `${r.so_id}|${r.fg_code}|${r.build_date}`;

/** Value at risk sits on every part row of a product line, so a plain sum counts it many
 *  times. We count each order-product-build day once. */
function valueOf(rows: Row[]) {
  const seen = new Map<string, number>();
  rows.forEach((r) => seen.set(productKey(r), r.value_at_risk || 0));
  let s = 0;
  seen.forEach((v) => (s += v));
  return s;
}
const worst = (rows: Row[]) => rows.reduce<Row["severity"]>((w, r) => (SEV_RANK[r.severity] < SEV_RANK[w] ? r.severity : w), "Watch");

export default function Inbox(_: { route: Route; go: Go }) {
  const { data, error } = useData(() => get<Row[]>("inbox"), []);
  const [lens, setLens] = useState<"ceo" | "buyer">("ceo");
  const [q, setQ] = useState("");
  const [f, setF] = useState<Record<string, string>>({});
  const [me, setMe] = useState("Rohan Mehta");

  const rows = useMemo(() => (data || []).filter((r) =>
    (!q || `${r.customer} ${r.so_id} ${r.fg_name} ${r.rm_name} ${r.rm_code} ${r.vendor} ${r.po_id} ${r.owner} ${r.root_cause}`.toLowerCase().includes(q.toLowerCase()))
    && Object.entries(f).every(([k, v]) => !v || (r as any)[k] === v)
    && (lens === "ceo" || r.owner === me)), [data, q, f, lens, me]);

  if (!data) return <Loading error={error} what="Loading the inbox…" />;
  const opts = (k: keyof Row) => [...new Set(data.map((r) => r[k] as string).filter(Boolean))].sort();
  const owners = opts("owner");
  const set = (k: string, v: string) => setF({ ...f, [k]: f[k] === v ? "" : v });

  return (
    <>
      <div className="row" style={{ alignItems: "baseline" }}>
        <h1>Value Chain Inbox</h1>
        <span className="muted">every open problem between an order and the stores · {data.length} rows</span>
        <span className="spacer" />
        <div className="chips">
          <button className={`chip ${lens === "ceo" ? "on" : ""}`} onClick={() => setLens("ceo")}>Whole factory</button>
          <button className={`chip ${lens === "buyer" ? "on" : ""}`} onClick={() => setLens("buyer")}>My work</button>
          {lens === "buyer" && (
            <select className="f" value={me} onChange={(e) => setMe(e.target.value)}>
              {owners.map((o) => <option key={o}>{o}</option>)}
            </select>
          )}
        </div>
      </div>

      <div className="stagebar mt">
        {STAGES.map((s, i) => {
          const r = rows.filter((x) => x.stage === s);
          return (
            <button key={s} className={`stage ${f.stage === s ? "on" : ""}`} onClick={() => set("stage", s)}>
              <small>{i + 1}. {s}</small>
              <strong>{r.length}</strong> <span className="small muted">{inr(valueOf(r), 1)}</span>
              {r.some((x) => x.severity === "Critical") && <div className="small sev-Critical">{r.filter((x) => x.severity === "Critical").length} critical</div>}
            </button>
          );
        })}
      </div>
      <p className="small muted" style={{ margin: "6px 2px 0" }}>
        A product line waiting on several parts shows up in each of their stages, so the stage values overlap and add up to more than the total value at risk below.
      </p>

      <div className="card mt">
        <div className="row">
          <input className="f" style={{ minWidth: 280 }} placeholder="Search order, part, supplier, PO…" value={q} onChange={(e) => setQ(e.target.value)} />
          {([["customer", "Customer"], ["owner", "Owner"], ["severity", "Severity"], ["vendor", "Supplier"], ["root_cause", "Root cause"]] as const).map(([k, label]) =>
            (lens === "ceo" || k !== "owner") && (
              <select key={k} className="f" value={f[k] || ""} onChange={(e) => setF({ ...f, [k]: e.target.value })}>
                <option value="">{label}: all</option>
                {(k === "severity" ? ["Critical", "Warning", "Watch"] : opts(k as keyof Row)).map((o) => <option key={o}>{o}</option>)}
              </select>
            ))}
          {(q || Object.values(f).some(Boolean)) && <button className="btn ghost" onClick={() => { setQ(""); setF({}); }}>Clear filters</button>}
        </div>
        <div className="grid g4 mt">
          <div className="tile"><small>Open problems</small><strong>{rows.length}</strong><span className="sub">{new Set(rows.map(productKey)).size} product lines</span></div>
          <div className="tile"><small>Value at risk</small><strong>{inr(valueOf(rows))}</strong><span className="sub">each product line counted once</span></div>
          <div className="tile"><small>Critical</small><strong className="sev-Critical">{rows.filter((r) => r.severity === "Critical").length}</strong><span className="sub">{rows.filter((r) => r.severity === "Warning").length} warning · {rows.filter((r) => r.severity === "Watch").length} watch</span></div>
          <div className="tile"><small>Orders affected</small><strong>{new Set(rows.map((r) => r.so_id)).size}</strong><span className="sub">{new Set(rows.map((r) => r.customer)).size} customers</span></div>
        </div>
      </div>

      {lens === "ceo" ? <CeoView rows={rows} onCustomer={(c) => set("customer", c)} onOwner={(o) => set("owner", o)} /> : <BuyerView rows={rows} onVendor={(v) => set("vendor", v)} />}
      <Tree rows={rows} />
    </>
  );
}

function groupBy<T>(rows: T[], key: (r: T) => string) {
  const m = new Map<string, T[]>();
  rows.forEach((r) => { const k = key(r); m.set(k, [...(m.get(k) || []), r]); });
  return [...m.entries()];
}

function CeoView({ rows, onCustomer, onOwner }: { rows: Row[]; onCustomer: (c: string) => void; onOwner: (o: string) => void }) {
  const cust = groupBy(rows, (r) => r.customer).map(([k, r]) => ({ k, v: valueOf(r), n: r.length, crit: r.filter((x) => x.severity === "Critical").length })).sort((a, b) => b.v - a.v);
  const own = groupBy(rows, (r) => r.owner).map(([k, r]) => ({ k, v: valueOf(r), n: r.length, crit: r.filter((x) => x.severity === "Critical").length, stages: [...new Set(r.map((x) => x.stage))] })).sort((a, b) => b.n - a.n);
  const maxV = Math.max(...cust.map((c) => c.v), 1);
  return (
    <div className="grid g2 mt">
      <div className="card">
        <h2>Which customers are at risk?</h2>
        <table><tbody>
          {cust.map((c) => (
            <tr key={c.k} className="click" onClick={() => onCustomer(c.k)}>
              <td><b>{c.k}</b><div className="small muted">{c.n} problems{c.crit ? <> · <span className="sev-Critical">{c.crit} critical</span></> : null}</div></td>
              <td style={{ width: "40%" }}><Bar value={c.v / maxV} color="var(--brand)" /></td>
              <td className="num"><b>{inr(c.v)}</b></td>
            </tr>
          ))}
        </tbody></table>
      </div>
      <div className="card">
        <h2>Who has the most?</h2>
        <table>
          <thead><tr><th>Owner</th><th className="num">Problems</th><th className="num">Critical</th><th className="num">Value at risk</th></tr></thead>
          <tbody>
            {own.map((o) => (
              <tr key={o.k} className="click" onClick={() => onOwner(o.k)}>
                <td><b>{o.k}</b><div className="small muted">{o.stages.join(" · ")}</div></td>
                <td className="num">{o.n}</td><td className="num sev-Critical">{o.crit || ""}</td><td className="num">{inr(o.v)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="note mt small">Value at risk overlaps between owners: one product line can wait on parts owned by several people.</p>
      </div>
    </div>
  );
}

function BuyerView({ rows, onVendor }: { rows: Row[]; onVendor: (v: string) => void }) {
  const urgent = [...rows].sort((a, b) => SEV_RANK[a.severity] - SEV_RANK[b.severity] || a.build_date.localeCompare(b.build_date) || b.days_in_stage - a.days_in_stage);
  const vend = groupBy(rows.filter((r) => r.vendor), (r) => r.vendor!).map(([k, r]) => ({
    k, n: r.length, crit: r.filter((x) => x.severity === "Critical").length, v: valueOf(r),
    first: r.map((x) => x.build_date).sort()[0], pos: [...new Set(r.map((x) => x.po_id))],
  })).sort((a, b) => b.crit - a.crit || b.v - a.v);
  return (
    <div className="grid mt" style={{ gridTemplateColumns: "1fr 2fr" }}>
      <div className="card">
        <h2>Call these suppliers first</h2>
        <table><tbody>
          {vend.slice(0, 10).map((v, i) => (
            <tr key={v.k} className="click" onClick={() => onVendor(v.k)}>
              <td className="num">{i + 1}</td>
              <td><b>{v.k}</b><div className="small muted">{v.pos.length} POs · first needed {day(v.first)}</div></td>
              <td className="num">{v.crit ? <span className="sev-Critical">{v.crit} critical</span> : <span className="muted">{v.n}</span>}<div className="small">{inr(v.v, 1)}</div></td>
            </tr>
          ))}
          {!vend.length && <tr><td className="muted">No supplier problems.</td></tr>}
        </tbody></table>
      </div>
      <div className="card">
        <h2>Most urgent first</h2>
        <table>
          <thead><tr><th>Severity</th><th>Build</th><th>Part</th><th>Stage</th><th className="num">Days</th><th>Supplier · PO</th></tr></thead>
          <tbody>
            {urgent.slice(0, 25).map((r) => (
              <tr key={r.row_id}>
                <td className={`sev-${r.severity}`}>{r.severity}</td>
                <td>{day(r.build_date)}</td>
                <td><b>{r.rm_name}</b><div className="small muted">{r.so_id} · {r.customer} · {r.fg_name}</div></td>
                <td>{r.stage}<div className="small muted">{r.root_cause}</div></td>
                <td className="num">{r.days_in_stage}</td>
                <td className="small">{r.vendor || "–"}<div className="mono muted">{r.po_id || ""}</div></td>
              </tr>
            ))}
          </tbody>
        </table>
        {urgent.length > 25 && <p className="muted small">Showing 25 of {urgent.length}. The full list is in the tree below.</p>}
      </div>
    </div>
  );
}

function Tree({ rows }: { rows: Row[] }) {
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [allOpen, setAllOpen] = useState(false);
  const isOpen = (k: string) => allOpen || open.has(k);
  const toggle = (k: string) => { const n = new Set(open); n.has(k) ? n.delete(k) : n.add(k); setOpen(n); setAllOpen(false); };
  const custs = groupBy(rows, (r) => r.customer).sort((a, b) => valueOf(b[1]) - valueOf(a[1]));
  const head = (k: string, label: React.ReactNode, r: Row[], level: number, extra?: React.ReactNode) => (
    <tr key={k} className="click" onClick={() => toggle(k)}>
      <td className={`lvl${level}`} style={{ paddingLeft: 10 + level * 22 }}><span className="toggle">{isOpen(k) ? "▾" : "▸"}</span>{label}</td>
      <td className="small muted">{extra}</td>
      <td className="num">{r.length}</td>
      <td className={`sev-${worst(r)}`}>{worst(r)}</td>
      <td className="num"><b>{inr(valueOf(r))}</b></td>
    </tr>
  );
  return (
    <div className="card mt">
      <div className="row"><h2 style={{ margin: 0 }}>Customer › Order › Product › Part</h2><span className="spacer" />
        <button className="btn ghost" onClick={() => { setAllOpen(true); }}>Expand all</button>
        <button className="btn ghost" onClick={() => { setAllOpen(false); setOpen(new Set()); }}>Collapse all</button></div>
      <table className="tree mt">
        <thead><tr><th>Where</th><th>Details</th><th className="num">Problems</th><th>Worst</th><th className="num">Value at risk</th></tr></thead>
        <tbody>
          {custs.map(([c, cr]) => [
            head(c, c, cr, 0, `${new Set(cr.map((r) => r.so_id)).size} orders`),
            ...(isOpen(c) ? groupBy(cr, (r) => r.so_id).map(([so, sr]) => [
              head(c + so, <span className="mono">{so}</span>, sr, 1, `due ${day(sr[0].so_due_date)} · order value ${inr(sr[0].so_value)}`),
              ...(isOpen(c + so) ? groupBy(sr, productKey).map(([pk, pr]) => [
                head(c + pk, pr[0].fg_name, pr, 2, <>build {day(pr[0].build_date)} · {num(pr[0].planned_qty)} pcs{pr[0].value_estimated && <span className="tag">value estimated</span>}</>),
                ...(isOpen(c + pk) ? pr.sort((a, b) => SEV_RANK[a.severity] - SEV_RANK[b.severity]).map((r) => (
                  <tr key={r.row_id}>
                    <td style={{ paddingLeft: 10 + 3 * 22 + 18 }}><b>{r.rm_name}</b> <span className="mono small muted">{r.rm_code}</span>
                      <div className="small">need {num(r.qty_needed)} · usable {num(r.qty_usable)}</div></td>
                    <td className="small"><b>{r.stage}</b> · {r.owner} · {r.days_in_stage} days<div className="muted">{r.root_cause}{r.vendor ? ` · ${r.vendor}` : ""}{r.po_id ? ` · ${r.po_id}` : ""}</div></td>
                    <td />
                    <td className={`sev-${r.severity}`}>{r.severity}</td>
                    <td />
                  </tr>
                )) : []),
              ]) : []),
            ]) : []),
          ])}
        </tbody>
      </table>
    </div>
  );
}
