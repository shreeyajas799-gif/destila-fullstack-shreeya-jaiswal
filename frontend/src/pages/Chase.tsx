import { useState } from "react";
import { ChaseItem, get } from "../api";
import { Go, Route } from "../App";
import { Loading, useData } from "../components/Bits";
import { day, inr, monthName, num, pct } from "../fmt";

export default function Chase({ route, go }: { route: Route; go: Go }) {
  const { data, error } = useData(() => get<ChaseItem[]>("chase", { as_of: route.asOf, month: route.month, limit: "150" }), [route.asOf, route.month]);
  const [owner, setOwner] = useState<string | null>(null);
  const [stage, setStage] = useState<string | null>(null);
  if (!data) return <Loading error={error} />;

  const count = (key: "owner" | "stage") => {
    const m = new Map<string, { n: number; v: number }>();
    data.forEach((c) => {
      const e = m.get(c[key]) || { n: 0, v: 0 };
      e.n++; e.v += c.value_unlocked || 0;
      m.set(c[key], e);
    });
    return [...m.entries()].sort((a, b) => b[1].v - a[1].v);
  };
  const rows = data.filter((c) => (!owner || c.owner === owner) && (!stage || c.stage === stage));

  return (
    <>
      <h1>Chase list · {monthName(route.month)}</h1>
      <p className="muted" style={{ marginTop: 0 }}>
        One row per part per order that holds the plan back. <b>Brings back</b> = planned value that becomes buildable this month if this part
        were here today (the model re-run with that part fixed). If another part blocks the same lines, the row says so.
      </p>
      <div className="card">
        <div className="row"><b style={{ width: 70 }}>Owner</b>
          <div className="chips">
            <button className={`chip ${!owner ? "on" : ""}`} onClick={() => setOwner(null)}>Everyone<b>{data.length}</b></button>
            {count("owner").map(([k, v]) => (
              <button key={k} className={`chip ${owner === k ? "on" : ""}`} onClick={() => setOwner(owner === k ? null : k)}>
                {k}<b>{v.n}</b> <span className="muted small">{inr(v.v, 1)}</span>
              </button>
            ))}
          </div>
        </div>
        <div className="row mt"><b style={{ width: 70 }}>Stage</b>
          <div className="chips">
            <button className={`chip ${!stage ? "on" : ""}`} onClick={() => setStage(null)}>All</button>
            {count("stage").map(([k, v]) => (
              <button key={k} className={`chip ${stage === k ? "on" : ""}`} onClick={() => setStage(stage === k ? null : k)}>{k}<b>{v.n}</b></button>
            ))}
          </div>
        </div>
      </div>

      <div className="card mt">
        <table>
          <thead>
            <tr><th>#</th><th>Do this</th><th>Owner</th><th>Part · order</th><th>Needed from</th><th>Supply now</th><th className="num">Brings back</th><th /></tr>
          </thead>
          <tbody>
            {rows.map((c) => {
              const best = c.sources.reduce((a, s) => Math.max(a, s.p_by_need_date ?? s.p_by_month_end), 0);
              const po = c.sources.find((s) => s.po_line_id && s.source !== "in_qc");
              return (
                <tr key={c.so_id + c.rm_code}>
                  <td className="num">{c.rank}</td>
                  <td style={{ maxWidth: 340 }}><b>{c.action}</b>
                    <div className="small muted">{c.stage}{c.vendor ? ` · ${c.vendor}` : ""}</div>
                    {c.needs_other_parts_too && <span className="tag grey" title="Fixing this alone brings back less than it holds: another part blocks the same lines">also needs other parts</span>}
                  </td>
                  <td><b>{c.owner}</b></td>
                  <td>{c.rm_name}<div className="small"><a onClick={() => go({ page: "explore", kind: "order", id: c.so_id })}>{c.so_id}</a> <span className="muted">· {c.customer} · {c.lines_affected} lines</span></div></td>
                  <td>{day(c.first_need_date)}</td>
                  <td className="small">need {num(c.need)} · stock {num(c.stock)} · coming {num(c.incoming)}
                    {c.sources.length > 0 && <div className="muted">{pct(best)} chance it is usable by {day(c.first_need_date)}</div>}</td>
                  <td className="num"><b>{inr(c.value_unlocked)}</b><div className="small muted">+{(c.score_gain_pts ?? 0).toFixed(1)} pts</div></td>
                  <td>{po && <button className="btn ghost small" onClick={() => go({ page: "whatif", extra: po.po_line_id! })}>What if it comes tomorrow?</button>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}
