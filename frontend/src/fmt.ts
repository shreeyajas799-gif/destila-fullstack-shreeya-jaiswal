// Number formats used everywhere. Money is in rupees, shown the Indian way (lakh / crore).
export function inr(v: number | null | undefined, digits = 2): string {
  if (v == null || isNaN(v)) return "–";
  const a = Math.abs(v);
  const sign = v < 0 ? "−" : "";
  if (a >= 1e7) return `${sign}₹${(a / 1e7).toFixed(digits)} Cr`;
  if (a >= 1e5) return `${sign}₹${(a / 1e5).toFixed(1)} L`;
  return `${sign}₹${Math.round(a).toLocaleString("en-IN")}`;
}

export const pct = (v: number | null | undefined, digits = 0) =>
  v == null || isNaN(v) ? "–" : `${(v * 100).toFixed(digits)}%`;

export const num = (v: number | null | undefined) =>
  v == null || isNaN(v) ? "–" : Math.round(v).toLocaleString("en-IN");

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export function day(iso: string | null | undefined, withWeekday = false): string {
  if (!iso) return "–";
  const d = new Date(iso + "T00:00:00");
  const s = `${d.getDate()} ${MONTHS[d.getMonth()]}`;
  return withWeekday ? `${DAYS[d.getDay()]} ${s}` : s;
}

export function monthName(m: string): string {
  const [y, mm] = m.split("-");
  return `${["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][+mm - 1]} ${y}`;
}

export const STATUS_COLOR: Record<string, string> = {
  Built: "#1757ac",
  "On track": "#0aac23",
  "At risk": "#fbb315",
  Unlikely: "#dc3c3d",
};

export const STATUS_HELP: Record<string, string> = {
  Built: "value already built",
  "On track": "90%+ likely to be built this month",
  "At risk": "50–90% likely",
  Unlikely: "under 50% likely",
};

export function statusOf(r: number): string {
  return r >= 0.9 ? "On track" : r >= 0.5 ? "At risk" : "Unlikely";
}

/** A round number at or above v, for chart axes (1, 2, 2.5, 5 x 10^n). */
export function niceMax(v: number): number {
  if (v <= 0) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v)));
  for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
  return 10 * p;
}
