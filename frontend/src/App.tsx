import { useEffect, useState } from "react";
import Overview from "./pages/Overview";
import Explore from "./pages/Explore";
import Chase from "./pages/Chase";
import WhatIf from "./pages/WhatIf";
import Backtest from "./pages/Backtest";
import DataIssues from "./pages/DataIssues";
import Inbox from "./pages/Inbox";

/** Everything a screen needs to know about where we are. Kept in the URL hash,
 *  so any screen can be shared as a link. */
export interface Route {
  page: string;           // overview | explore | chase | whatif | backtest | data | inbox
  month: string;
  asOf: string;
  kind?: string;          // explore: day | order | product | line
  id?: string;
  extra?: string;         // e.g. what-if prefill
}

const TODAY = "2026-12-15";
const DEFAULT: Route = { page: "overview", month: "2026-12", asOf: TODAY };

function parse(): Route {
  const h = window.location.hash.replace(/^#\/?/, "");
  const [path, q] = h.split("?");
  const [page, kind, id] = (path || "").split("/");
  const p = new URLSearchParams(q || "");
  return {
    page: page || DEFAULT.page,
    kind: kind || undefined,
    id: id ? decodeURIComponent(id) : undefined,
    month: p.get("month") || DEFAULT.month,
    asOf: p.get("asof") || DEFAULT.asOf,
    extra: p.get("x") || undefined,
  };
}

export function href(r: Partial<Route>, base: Route): string {
  const m = { ...base, kind: undefined, id: undefined, extra: undefined, ...r };
  const path = [m.page, m.kind, m.id && encodeURIComponent(m.id)].filter(Boolean).join("/");
  const q = new URLSearchParams({ month: m.month, asof: m.asOf });
  if (m.extra) q.set("x", m.extra);
  return `#/${path}?${q}`;
}

export type Go = (r: Partial<Route>) => void;

const TABS: [string, string][] = [
  ["overview", "Month"],
  ["explore", "Drill down"],
  ["chase", "Chase list"],
  ["whatif", "What-if"],
  ["backtest", "Back-test"],
  ["data", "Data issues"],
  ["inbox", "Inbox"],
];

const MONTHS = [
  ["2026-10", "October 2026"],
  ["2026-11", "November 2026"],
  ["2026-12", "December 2026 (this month)"],
  ["2027-01", "January 2027 (draft plan)"],
];

export default function App() {
  const [route, setRoute] = useState<Route>(parse);
  useEffect(() => {
    const on = () => {
      setRoute(parse());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  const go: Go = (r) => {
    window.location.hash = href(r, route);
  };

  const Page = { overview: Overview, explore: Explore, chase: Chase, whatif: WhatIf, backtest: Backtest, data: DataIssues, inbox: Inbox }[route.page] || Overview;
  const showsMonth = !["backtest", "data", "inbox"].includes(route.page);

  return (
    <>
      <header className="top">
        <div className="row">
          <div className="brand">Destila <i>·</i> Plan Readiness</div>
          <nav>
            {TABS.map(([p, label]) => (
              <a key={p} href={href({ page: p }, route)} className={route.page === p ? "on" : ""}>{label}</a>
            ))}
          </nav>
          {showsMonth && (
            <>
              <label>
                Plan month
                <select value={route.month} onChange={(e) => go({ page: route.page, month: e.target.value })}>
                  {MONTHS.map(([m, l]) => <option key={m} value={m}>{l}</option>)}
                </select>
              </label>
              <label title="Score using only what was known on the morning of this date">
                As of
                <input type="date" value={route.asOf} min="2026-10-05" max="2027-01-31"
                       onChange={(e) => e.target.value && go({ page: route.page, asOf: e.target.value })} />
              </label>
            </>
          )}
        </div>
      </header>
      <main className="wrap">
        <Page route={route} go={go} />
      </main>
    </>
  );
}
