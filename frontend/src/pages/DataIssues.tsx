import { get } from "../api";
import { Go, Route } from "../App";
import { Loading, useData } from "../components/Bits";
import { num } from "../fmt";

const SEV: Record<string, string> = { warning: "Fixed or flagged", info: "Checked, explained" };

export default function DataIssues(_: { route: Route; go: Go }) {
  const { data, error } = useData(() => get<any[]>("data-issues"), []);
  if (!data) return <Loading error={error} />;
  return (
    <>
      <h1>Data issues found, and what we did</h1>
      <p className="muted" style={{ marginTop: 0, maxWidth: 900 }}>
        Nothing is fixed silently. Every rule below runs when the data is loaded; lines it touches carry a tag on the other screens
        (for example <span className="tag">Stock record missing (estimated)</span> or <span className="tag">BOM not approved</span>).
      </p>
      <div className="card">
        <table>
          <thead><tr><th>Table</th><th>What we found</th><th className="num">Rows</th><th>What we did</th><th>Examples</th></tr></thead>
          <tbody>
            {data.map((d, i) => (
              <tr key={i}>
                <td className="mono small">{d.table_name}</td>
                <td><b>{d.issue}</b><div><span className={`tag ${d.severity === "info" ? "grey" : ""}`}>{SEV[d.severity] || d.severity}</span></div></td>
                <td className="num">{num(d.rows_affected)}</td>
                <td style={{ maxWidth: 520 }}>{d.how_handled}</td>
                <td className="small muted mono" style={{ maxWidth: 220, wordBreak: "break-word" }}>{d.examples}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
