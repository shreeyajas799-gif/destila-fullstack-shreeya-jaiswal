import { useState } from "react";
import { Summary } from "../api";
import { day, inr, niceMax, pct, STATUS_COLOR } from "../fmt";
import { Tooltip } from "./Bits";

const ORDER = ["Built", "On track", "At risk", "Unlikely"] as const;

/** Planned value per build day, split by how likely each line is to be built.
 *  Bar height = what the plan asked for that day; colours = where it stands. */
export function DayChart({ s, onDay, height = 260 }: { s: Summary; onDay: (d: string) => void; height?: number }) {
  const [hover, setHover] = useState<{ i: number; x: number; y: number } | null>(null);
  const days = s.days;
  const max = niceMax(Math.max(...days.map((d) => d.planned_value), 1));
  const W = 1000;
  const H = height;
  const padL = 70, padR = 24, padB = 34, padT = 10;  // padR keeps the last date label inside the chart
  const plotH = H - padB - padT;
  const bw = (W - padL - padR) / days.length;
  const y = (v: number) => padT + plotH - (v / max) * plotH;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  const asOf = s.as_of;

  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Planned value per day by status">
        {ticks.map((t) => (
          <g key={t}>
            <line x1={padL} x2={W - padR} y1={y(t)} y2={y(t)} stroke="#e7e5e4" />
            <text x={padL - 8} y={y(t) + 4} textAnchor="end" fontSize="13" fill="#5e5e5e">
              {inr(t, 2)}
            </text>
          </g>
        ))}
        {days.map((d, i) => {
          let acc = 0;
          const x = padL + i * bw + 2;
          const w = Math.max(bw - 4, 2);
          const isPast = d.date < asOf;
          const segs = ORDER.map((k) => {
            const v = (d as any)[k] as number;
            const y0 = y(acc);
            acc += v;
            const y1 = y(acc);
            return v > 0 ? { k, y: y1, h: Math.max(y0 - y1 - 2, 1) } : null;
          }).filter(Boolean) as { k: string; y: number; h: number }[];
          return (
            <g
              key={d.date}
              style={{ cursor: "pointer" }}
              onClick={() => onDay(d.date)}
              onMouseMove={(e) => setHover({ i, x: e.clientX, y: e.clientY })}
              onMouseLeave={() => setHover(null)}
            >
              <rect x={x - 2} y={padT} width={bw} height={plotH} fill={hover?.i === i ? "#f4ece6" : "transparent"} />
              {segs.map((sg, j) => (
                <rect key={sg.k} x={x} y={sg.y} width={w} height={sg.h} fill={STATUS_COLOR[sg.k]}
                      rx={j === segs.length - 1 ? 3 : 0} />
              ))}
              {(i % Math.ceil(days.length / 16) === 0 || d.date === asOf) && (
                <text x={x + w / 2} y={H - 12} textAnchor="middle" fontSize="13"
                      fill={d.date === asOf ? "#a84b1f" : "#5e5e5e"} fontWeight={d.date === asOf ? 700 : 400}>
                  {day(d.date)}
                </text>
              )}
              {isPast && <rect x={x} y={H - padB + 2} width={w} height={3} fill="#c9c6c3" />}
            </g>
          );
        })}
        {days.some((d) => d.date >= asOf) && days.some((d) => d.date < asOf) && (() => {
          const i = days.findIndex((d) => d.date >= asOf);
          const x = padL + i * bw;
          return (
            <g>
              <line x1={x} x2={x} y1={padT} y2={H - padB} stroke="#a84b1f" strokeDasharray="4 4" strokeWidth="2" />
              <text x={x + 6} y={padT + 14} fontSize="13" fill="#a84b1f" fontWeight="700">Today</text>
            </g>
          );
        })()}
      </svg>
      <div className="legend">
        {ORDER.map((k) => (
          <span key={k}><i className="dot" style={{ background: STATUS_COLOR[k] }} />{k}</span>
        ))}
        <span className="muted">· Bar = value planned that day: built part, then the rest by how likely it is · click a day to open it</span>
      </div>
      {hover && (() => {
        const d = days[hover.i];
        return (
          <Tooltip x={hover.x} y={hover.y}>
            <div className="t">{day(d.date, true)}</div>
            <div className="r"><span>Planned</span><b>{inr(d.planned_value)}</b></div>
            <div className="r"><span>Expected to be built</span><b>{inr(d.expected_value)}</b></div>
            <div className="r"><span>Readiness</span><b>{pct(d.score)}</b></div>
            <div className="r"><span>Already built</span><span>{inr(d.Built)}</span></div>
            {ORDER.slice(1).map((k) => (d as any)[k] > 0 && (
              <div className="r" key={k}><span><i className="dot" style={{ background: STATUS_COLOR[k] }} /> {k}</span><span>{inr((d as any)[k])}</span></div>
            ))}
            <div className="r"><span>Plan lines</span><span>{d.lines}</span></div>
          </Tooltip>
        );
      })()}
    </div>
  );
}
