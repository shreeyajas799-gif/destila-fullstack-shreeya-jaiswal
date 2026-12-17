import { useState } from "react";
import { get } from "../api";
import { Go, Route } from "../App";
import { Loading, Tooltip, useData } from "../components/Bits";
import { day, inr, niceMax, pct } from "../fmt";

const PRED = "#257de0";   // series slot 1
const ACT = "#f47230";    // series slot 2

export default function Backtest({ route }: { route: Route; go: Go }) {
  const { data, error } = useData(() => get<any>("backtest"), []);
  if (!data) return <Loading error={error} what="Re-running the model as of 1 Nov and 1 Dec (five versions each)…" />;
  const cases = Object.values(data.cases) as any[];
  return (
    <>
      <h1>Back-test: did the score predict what got built?</h1>
      <p className="muted" style={{ marginTop: 0, maxWidth: 900 }}>
        The model is run as of a past morning using <b>only data dated before it</b>: POs, approvals, receipts, quality checks, stock and
        builds. Then it is compared with what was actually built. A test in the code proves no later data leaks in: deleting every receipt
        and build after 1 Nov leaves the 1 Nov score unchanged.
      </p>
      <div className="grid g2">
        {cases.map((c) => <Case key={c.as_of} c={c} />)}
      </div>

      <div className="card mt">
        <h2>Each idea, switched on one at a time</h2>
        <p className="muted small" style={{ marginTop: -6 }}>
          Brier score = average squared gap between predicted and actual share built, per plan line (0 is perfect, lower is better).
          The model was tuned on 1 Nov; 1 Dec is the check on data it had not seen.
        </p>
        <table>
          <thead><tr><th>Version</th><th>As of</th><th className="num">Predicted</th><th className="num">Actual</th><th className="num">Month error</th><th className="num">Order error</th><th className="num">Brier</th></tr></thead>
          <tbody>
            {data.versions.map((v: any) => (
              <tr key={v.as_of + v.version} style={v.version === "v4" ? { background: "#fbf6f2" } : {}}>
                <td><b>{v.version}</b> {v.label}</td>
                <td>{day(v.as_of)}</td>
                <td className="num">{pct(v.predicted, 1)}</td>
                <td className="num">{pct(v.actual, 1)}</td>
                <td className="num"><b>{v.month_error_pts > 0 ? "+" : ""}{v.month_error_pts.toFixed(1)} pts</b></td>
                <td className="num">{pct(v.order_mae, 1)}</td>
                <td className="num"><b>{v.brier.toFixed(3)}</b></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="callout mt">
        <b>What the back-test taught us.</b> Two data fixes changed most: the stock snapshot has no row for some received parts (reading
        only the snapshot predicted 26% for November, against 50% actual) and spreading rejections evenly made exact-quantity POs look
        short. With perfect knowledge of arrival dates the same build logic predicts 49% against 50% actual, so the logic is right and the
        rest of the error is in forecasting deliveries. On 1 Nov the model is still too careful (41% vs 50%): several POs that looked
        stuck arrived late in November. We report that rather than tune it away on one month.
      </div>
    </>
  );
}

function Case({ c }: { c: any }) {
  const [hover, setHover] = useState<{ i: number; x: number; y: number } | null>(null);
  const days = c.days as any[];
  const max = niceMax(Math.max(...days.map((d) => Math.max(d.expected, d.actual)), 1));
  const W = 600, H = 220, padL = 60, padB = 28, padT = 8;
  const plotH = H - padB - padT;
  const bw = (W - padL) / days.length;
  const y = (v: number) => padT + plotH - (v / max) * plotH;
  return (
    <div className="card">
      <h2 style={{ marginBottom: 4 }}>As of {day(c.as_of)}</h2>
      <p className="muted small" style={{ marginTop: 0 }}>{c.label} · {c.lines} plan lines · {inr(c.planned_value)} planned</p>
      <div className="grid g3">
        <div className="tile"><small>We said</small><strong style={{ color: PRED }}>{pct(c.predicted)}</strong></div>
        <div className="tile"><small>Got built</small><strong style={{ color: "#c2541b" }}>{pct(c.actual)}</strong></div>
        <div className="tile"><small>Gap</small><strong>{c.month_error_pts > 0 ? "+" : ""}{c.month_error_pts.toFixed(1)} pts</strong></div>
      </div>
      <h3 className="mt">Per build day</h3>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Predicted versus actual value per day">
        {[0, 0.5, 1].map((f) => (
          <g key={f}><line x1={padL} x2={W} y1={y(f * max)} y2={y(f * max)} stroke="#e7e5e4" />
            <text x={padL - 6} y={y(f * max) + 4} textAnchor="end" fontSize="12" fill="#5e5e5e">{inr(f * max, 1)}</text></g>
        ))}
        {days.map((d, i) => {
          const x = padL + i * bw;
          const w = Math.max(bw / 2 - 2, 1);
          return (
            <g key={d.day} onMouseMove={(e) => setHover({ i, x: e.clientX, y: e.clientY })} onMouseLeave={() => setHover(null)}>
              <rect x={x} y={padT} width={bw} height={plotH} fill={hover?.i === i ? "#f4ece6" : "transparent"} />
              <rect x={x + 1} y={y(d.expected)} width={w} height={Math.max(y(0) - y(d.expected), 0)} fill={PRED} rx={2} />
              <rect x={x + 1 + w + 2} y={y(d.actual)} width={w} height={Math.max(y(0) - y(d.actual), 0)} fill={ACT} rx={2} />
              {i % 4 === 0 && <text x={x + bw / 2} y={H - 8} textAnchor="middle" fontSize="12" fill="#5e5e5e">{day(d.day)}</text>}
            </g>
          );
        })}
      </svg>
      <div className="legend"><span><i className="dot" style={{ background: PRED }} />Predicted value built</span><span><i className="dot" style={{ background: ACT }} />Actually built</span></div>
      {hover && (() => {
        const d = days[hover.i];
        return <Tooltip x={hover.x} y={hover.y}><div className="t">{day(d.day, true)}</div>
          <div className="r"><span>Planned</span><b>{inr(d.planned)}</b></div>
          <div className="r"><span>Predicted</span><b>{inr(d.expected)}</b></div>
          <div className="r"><span>Actual</span><b>{inr(d.actual)}</b></div></Tooltip>;
      })()}
      <h3 className="mt">When we said X%, how much got built?</h3>
      <table>
        <thead><tr><th>We said</th><th className="num">Lines</th><th className="num">Average said</th><th className="num">Actually built</th></tr></thead>
        <tbody>
          {c.calibration.map((b: any) => (
            <tr key={b.bin}><td>{b.bin}</td><td className="num">{b.lines}</td><td className="num">{pct(b.predicted)}</td><td className="num"><b>{pct(b.actual)}</b></td></tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
