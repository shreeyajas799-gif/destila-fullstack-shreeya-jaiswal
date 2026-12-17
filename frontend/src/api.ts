// Small fetch wrapper with an in-memory cache, so moving between screens is instant
// and every screen reads the very same numbers.
const cache = new Map<string, Promise<any>>();

export function get<T = any>(path: string, params: Record<string, string> = {}): Promise<T> {
  const qs = new URLSearchParams(params).toString();
  const url = `/api/${path}${qs ? "?" + qs : ""}`;
  if (!cache.has(url)) {
    cache.set(
      url,
      fetch(url).then(async (r) => {
        if (!r.ok) {
          cache.delete(url);
          throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
        }
        return r.json();
      }),
    );
  }
  return cache.get(url)!;
}

export async function post<T = any>(path: string, body: unknown): Promise<T> {
  const r = await fetch(`/api/${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}

export type Status = "Built" | "On track" | "At risk" | "Unlikely";

export interface Kpi {
  score: number;
  planned_value: number;
  expected_value: number;
  value_at_risk: number;
  built_value: number;
  planned_qty: number;
  expected_qty: number;
  built_qty: number;
  lines: number;
  lines_built: number;
  lines_on_track: number;
  lines_at_risk: number;
  lines_unlikely: number;
}

export interface Line {
  plan_line_id: string;
  date: string;
  past: boolean;
  so_id: string;
  customer: string;
  fg_code: string;
  fg_name: string;
  planned_qty: number;
  built_qty: number;
  remaining: number;
  expected_qty: number;
  readiness: number;
  p_due: number;
  planned_value: number;
  expected_value: number;
  value_at_risk: number;
  status: Status;
  blocker_rm: string | null;
  blocker_name: string | null;
  blocker_p: number | null;
  flags: string[];
}

export interface Group {
  planned_value: number;
  expected_value: number;
  built_value: number;
  value_at_risk: number;
  score: number;
  lines: number;
  planned_qty: number;
  expected_qty: number;
  [k: string]: any;
}

export interface Summary {
  as_of: string;
  month: string;
  plan_kind: "final" | "draft";
  kpi: Kpi;
  split: Record<string, number>;
  split_lines: Record<string, number>;
  fairness: {
    unplanned_value: number;
    unplanned_lines: { so_id: string; fg_code: string; qty_not_planned: number; value: number; planned_later: number }[];
    orders_due: number;
    lines_planned_after_due_date: number;
    value_planned_after_due_date: number;
  };
  days: (Group & { date: string; Built: number; "On track": number; "At risk": number; Unlikely: number })[];
  orders: (Group & { so_id: string; customer: string; due_date: string })[];
  products: (Group & { fg_code: string; name: string })[];
  customers: (Group & { customer: string })[];
  lines: Line[];
  cancelled: { plan_line_id: string; build_date: string; so_id: string; fg_code: string; planned_qty: number }[];
  carry_over_lines: number;
  meta: { snapshot_used: string; end_day: number; n_sims: number };
}

export interface Source {
  source: "po_open" | "po_draft" | "in_qc" | "whatif";
  po_id: string | null;
  po_line_id: string | null;
  vendor_id: string | null;
  vendor?: string | null;
  buyer?: string | null;
  qty: number;
  promised_date: string | null;
  expected_date: string | null;
  p_by_month_end: number;
  p_by_need_date: number | null;
  vendor_median_delay_days?: number;
  vendor_on_time_share?: number;
  vendor_reject_rate?: number;
}

export interface ChaseItem {
  rank: number;
  so_id: string;
  customer: string;
  rm_code: string;
  rm_name: string;
  action: string;
  stage: string;
  owner: string;
  owner_id: string;
  po_id: string | null;
  vendor: string | null;
  value_held: number;
  value_unlocked: number | null;
  score_gain_pts: number | null;
  lines_affected: number;
  needs_other_parts_too: boolean;
  first_need_date: string | null;
  need: number;
  stock: number;
  incoming: number;
  gap_if_all_arrive: number;
  sources: Source[];
}
