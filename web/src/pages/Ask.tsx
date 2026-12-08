import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend as ChartLegend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { post, type AskResult } from "../api";
import { Note } from "../components/ui";

const EXAMPLES = [
  "Which city has the most punctual trains this week?",
  "What are the 5 least punctual buses in Adelaide?",
  "At what hour are Sydney buses latest on weekdays?",
  "How has Melbourne's on-time rate changed day by day?",
  "Which Adelaide routes run early most often?",
  "Are any live feeds down right now?",
];
const SERIES = ["#1A2633", "#D99A12", "#0B8A7A"];

const label = (col: string) => col.replace(/_/g, " ").replace(/\bpct\b/, "%").replace(/\bmin\b/, "(min)");

export function Ask() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const ask = async (q: string) => {
    const text = q.trim();
    if (text.length < 4 || busy) return;
    setQuestion(text); setBusy(true); setError(null);
    try { setResult(await post<AskResult>("/api/ask", { question: text })); }
    catch (e) { setError((e as Error).message); setResult(null); }
    finally { setBusy(false); }
  };

  return (
    <>
      <header className="page-head">
        <h1>Ask the data</h1>
        <p className="lede">Ask a question in plain English. An AI model writes a database query over the punctuality tables,
          runs it, and answers from the rows it gets back. The query is always shown, so you can check its working.</p>
      </header>

      <form className="ask-form" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
        <label htmlFor="q" className="sr-only">Your question</label>
        <input id="q" value={question} maxLength={300} placeholder="e.g. Which Sydney train line is most reliable?"
          onChange={(e) => setQuestion(e.target.value)} disabled={busy} />
        <button type="submit" disabled={busy || question.trim().length < 4}>{busy ? "Thinking…" : "Ask"}</button>
      </form>
      <ul className="examples" aria-label="Example questions">
        {EXAMPLES.map((q) => <li key={q}><button type="button" onClick={() => ask(q)} disabled={busy}>{q}</button></li>)}
      </ul>

      {error && <Note kind="error">{error}</Note>}
      {busy && <p className="loading" role="status">Writing a query and checking the numbers…</p>}
      {result && !busy && <Answer r={result} />}
    </>
  );
}

function Answer({ r }: { r: AskResult }) {
  const data = r.rows.map((row) => Object.fromEntries(r.columns.map((c, i) => [c, row[i]])));
  const { chart } = r;
  return (
    <section className="ask-answer" aria-live="polite">
      <p className="ask-q">{r.question}</p>
      <p className="ask-a">{r.answer}</p>
      {!r.sql && /journey page/i.test(r.answer) && <p><a href="#/journey" className="journey-link">Open Journey</a></p>}

      {chart.type !== "none" && chart.x && chart.y && (
        <div className="chart">
          {chart.title && <p className="small muted chart-title">{chart.title}</p>}
          <ResponsiveContainer width="100%" height={280}>
            {chart.type === "bar" ? (
              <BarChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -4 }}>
                <CartesianGrid stroke="#D9DFE4" vertical={false} />
                <XAxis dataKey={chart.x} tick={{ fontSize: 12 }} interval={0} angle={data.length > 8 ? -30 : 0}
                  textAnchor={data.length > 8 ? "end" : "middle"} height={data.length > 8 ? 60 : 30} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                {chart.y.length > 1 && <ChartLegend formatter={label} />}
                {chart.y.map((y, i) => <Bar key={y} dataKey={y} name={label(y)} fill={SERIES[i]} radius={[3, 3, 0, 0]} />)}
              </BarChart>
            ) : (
              <LineChart data={data} margin={{ top: 8, right: 16, bottom: 0, left: -4 }}>
                <CartesianGrid stroke="#D9DFE4" vertical={false} />
                <XAxis dataKey={chart.x} tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                {chart.y.length > 1 && <ChartLegend formatter={label} />}
                {chart.y.map((y, i) => <Line key={y} dataKey={y} name={label(y)} stroke={SERIES[i]} strokeWidth={2.5} dot={{ r: 3 }} />)}
              </LineChart>
            )}
          </ResponsiveContainer>
        </div>
      )}

      {r.rows.length > 0 && (
        <div className="table-wrap ask-table">
          <table className="league">
            <thead><tr>{r.columns.map((c) => <th key={c} className={typeof r.rows[0][r.columns.indexOf(c)] === "number" ? "num" : ""}>{label(c)}</th>)}</tr></thead>
            <tbody>
              {r.rows.slice(0, 50).map((row, i) => (
                <tr key={i}>{row.map((v, j) => <td key={j} className={typeof v === "number" ? "num" : ""}>{format(v)}</td>)}</tr>
              ))}
            </tbody>
          </table>
          {r.rows.length > 50 && <p className="small muted">Showing 50 of {r.rows.length}{r.truncated ? "+" : ""} rows.</p>}
        </div>
      )}

      {r.sql && (
        <details className="sql">
          <summary>See the query</summary>
          <pre><code>{r.sql}</code></pre>
        </details>
      )}
      <p className="small muted">Answered by {r.model} in {r.elapsed_s}s{r.cached ? " (from cache)" : ""}. AI can make mistakes:
        the query and the rows above are the source of truth.</p>
    </section>
  );
}

function format(v: unknown): string {
  if (v == null) return "–";
  if (typeof v === "number") return Number.isInteger(v) ? v.toLocaleString("en-AU") : v.toFixed(Math.abs(v) < 10 ? 2 : 1);
  if (typeof v === "boolean") return v ? "yes" : "no";
  return String(v);
}
