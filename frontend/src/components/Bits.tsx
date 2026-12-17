import { ReactNode, useEffect, useState } from "react";
import { STATUS_COLOR } from "../fmt";

export function StatusPill({ status }: { status: string }) {
  return (
    <span className="pill">
      <span className="dot" style={{ background: STATUS_COLOR[status] }} />
      {status}
    </span>
  );
}

export function Bar({ value, color }: { value: number; color?: string }) {
  const v = Math.max(0, Math.min(1, value || 0));
  return (
    <div className="bar" title={`${Math.round(v * 100)}%`}>
      <i style={{ width: `${v * 100}%`, background: color || "var(--built)" }} />
    </div>
  );
}

export function useData<T>(load: () => Promise<T>, deps: unknown[]): { data?: T; error?: string } {
  const [state, setState] = useState<{ data?: T; error?: string }>({});
  useEffect(() => {
    let live = true;
    setState({});
    load().then(
      (data) => live && setState({ data }),
      (e) => live && setState({ error: String(e.message || e) }),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
  return state;
}

export function Loading({ error, what = "Working out the plan…" }: { error?: string; what?: string }) {
  if (error) return <div className="err">Could not load: {error}</div>;
  return <div className="loading">{what}</div>;
}

export function Tooltip({ x, y, children }: { x: number; y: number; children: ReactNode }) {
  const left = Math.min(x + 14, window.innerWidth - 260);
  return (
    <div className="tip" style={{ left, top: y + 14 }}>
      {children}
    </div>
  );
}

export function Flags({ flags }: { flags: string[] }) {
  if (!flags?.length) return null;
  return (
    <>
      {flags.map((f) => (
        <span key={f} className="tag" title="Data problem on this line, see Data issues">
          {f}
        </span>
      ))}
    </>
  );
}
