import { get, ChaseItem, Summary } from "../api";
import { Go, Route } from "../App";
import { Bar, Loading, useData } from "../components/Bits";
import { DayChart } from "../components/DayChart";
import { day, inr, monthName, num, pct, STATUS_COLOR, STATUS_HELP } from "../fmt";

const STATUSES = ["Built", "On track", "At risk", "Unlikely"];

export default function Overview({ route, go }: { route: Route; go: Go }) {
  const p = { as_of: route.asOf, month: route.month };
  const { data, error } = useData(
    () => Promise.all([get<Summary>("summary", p), get<ChaseItem[]>("chase", { ...p, limit: "5" })]),
    [route.asOf, route.month],
  );
  if (!data) return <Loading error={error} />;
  const [s, chase] = data;
  const k = s.kpi;
  // Built value + the unbuilt rest of each line by its status: adds up to the plan exactly.
  const byStatus: Record<string, { value: number; n: number }> = {};
  STATUSES.forEach((x) => (byStatus[x] = { value: s.split[x], n: s.split_lines[x] }));
  const isDraft = s.plan_kind === "draft";
  const monthOver = s.meta.end_day < 0;

  return (
    <>
      <div className="row" style={{ alignItems: "baseline" }}>
        <h1>{monthName(s.month)} plan</h1>
        <span className="muted">as of the morning of {day(s.as_of, true)} · {k.lines} plan lines</span>
        {isDraft && <span className="tag">Draft plan</span>}
      </div>

      <div className="card mt hero">
        <div>
          <div className="big" style={{ color: k.score >= 0.9 ? "var(--ok)" : k.score >= 0.5 ? "#a86f00" : "var(--bad)" }}>
            {pct(k.score)}
          </div>
          <div className="sentence">
            {monthOver ? "of the plan was built." : <>of the plan's value is expected to be <b>built by {day(endOfMonth(s.month))}</b>.</>}
            <br />
            <b>{inr(k.expected_value)}</b> of <b>{inr(k.planned_value)}</b> planned. <b style={{ color: "var(--bad)" }}>{inr(k.value_at_risk)}</b> at risk.
          </div>
        </div>
        <div>
          <div className="meter" aria-label="Planned value by status">
            {STATUSES.map((st) => byStatus[st].value > 0 && (
              <i key={st} style={{ width: `${(byStatus[st].value / k.planned_value) * 100}%`, background: STATUS_COLOR[st] }}
                 title={`${st}: ${inr(byStatus[st].value)}`} />
            ))}
          </div>
          <div className="grid g2 mt" style={{ gap: 10 }}>
            {STATUSES.map((st) => (
              <div key={st} className="tile click" onClick={() => go({ page: "explore", kind: "status", id: st })}>
                <small><i className="dot" style={{ background: STATUS_COLOR[st] }} /> {st} <span className="muted">· {STATUS_HELP[st]}</span></small>
                <strong>{inr(byStatus[st].value, 1)}</strong>
                <span className="sub">{st === "Built"
                  ? `${num(k.built_qty)} pcs · ${k.lines_built} lines done${byStatus[st].n > k.lines_built ? `, ${byStatus[st].n - k.lines_built} part-built` : ""}`
                  : `still to build on ${byStatus[st].n} lines`}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="card mt">
        <div className="row"><h2 style={{ margin: 0 }}>Day by day</h2><span className="spacer" />
          <span className="muted small">Already built so far: <b>{inr(k.built_value)}</b> ({pct(k.built_value / k.planned_value)})</span></div>
        <DayChart s={s} onDay={(d) => go({ page: "explore", kind: "day", id: d })} />
      </div>

      <div className="grid g2 mt">
        <div className="card">
          <div className="row"><h2 style={{ margin: 0 }}>Chase these first</h2><span className="spacer" />
            <a href="#" onClick={(e) => { e.preventDefault(); go({ page: "chase" }); }}>Full chase list →</a></div>
          <p className="muted small" style={{ margin: "4px 0 10px" }}>Ranked by how much planned value comes back if it is fixed.</p>
          <table>
            <thead><tr><th>#</th><th>Action</th><th>Owner</th><th className="num">Brings back</th></tr></thead>
            <tbody>
              {chase.map((c) => (
                <tr key={c.so_id + c.rm_code} className="click" onClick={() => go({ page: "explore", kind: "order", id: c.so_id })}>
                  <td>{c.rank}</td>
                  <td><b>{c.action}</b><div className="small muted">{c.rm_name} · {c.so_id} {c.customer}</div></td>
                  <td>{c.owner}</td>
                  <td className="num"><b>{inr(c.value_unlocked)}</b><div className="small muted">+{(c.score_gain_pts ?? 0).toFixed(1)} pts</div></td>
                </tr>
              ))}
              {!chase.length && <tr><td colSpan={4} className="muted">Nothing to chase.</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="card">
          <div className="row"><h2 style={{ margin: 0 }}>Orders with most value at risk</h2></div>
          <p className="muted small" style={{ margin: "4px 0 10px" }}>Click an order to see its lines, parts and POs.</p>
          <table>
            <thead><tr><th>Order</th><th>Customer</th><th className="num">At risk</th><th>Readiness</th></tr></thead>
            <tbody>
              {s.orders.slice(0, 7).map((o) => (
                <tr key={o.so_id} className="click" onClick={() => go({ page: "explore", kind: "order", id: o.so_id })}>
                  <td className="mono">{o.so_id}</td>
                  <td>{o.customer}<div className="small muted">due {day(o.due_date)}</div></td>
                  <td className="num"><b>{inr(o.value_at_risk)}</b></td>
                  <td style={{ width: 130 }}><div className="row" style={{ gap: 8, flexWrap: "nowrap" }}><Bar value={o.score} /><span className="small">{pct(o.score)}</span></div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="callout mt">
        <b>Not counted in this score, on purpose.</b>{" "}
        {s.fairness.unplanned_value > 0 && <>Orders due in {monthName(s.month).split(" ")[0]} worth <b>{inr(s.fairness.unplanned_value)}</b> are not in this month's plan (moving a hard build out of the month would otherwise raise the score). </>}
        {s.fairness.lines_planned_after_due_date > 0 && <><b>{s.fairness.lines_planned_after_due_date}</b> lines ({inr(s.fairness.value_planned_after_due_date)}) are planned after the customer's due date. </>}
        {s.cancelled.length > 0 && <><b>{s.cancelled.length}</b> plan lines belong to cancelled orders ({s.cancelled.map((c) => c.so_id).filter((v, i, a) => a.indexOf(v) === i).join(", ")}) and should be removed. </>}
        {s.carry_over_lines > 0 && <><b>{s.carry_over_lines}</b> unbuilt lines from earlier months use parts first.</>}
      </div>
      <p className="note mt">
        How to read this: for every plan line we check each part (stock held for the order, parts in quality check, open POs),
        estimate when each PO really arrives from that supplier's delivery record, and simulate the rest of the month {s.meta.n_sims} times.
        Readiness = expected share of planned value built by month end. Stock checked against the {day(s.meta.snapshot_used)} snapshot.
      </p>
    </>
  );
}

function endOfMonth(m: string) {
  const [y, mm] = m.split("-").map(Number);
  const d = new Date(Date.UTC(y, mm, 0));
  return d.toISOString().slice(0, 10);
}
