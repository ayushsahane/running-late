import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CITIES, type Compare as Data } from "../api";
import { Loading, Note, OnTimeBar } from "../components/ui";
import { MODE_NAMES, hourLabel, mins, pct, shortDate } from "../format";
import { useFetch } from "../useFetch";

const CITY_COLORS: Record<string, string> = { adelaide: "#C2412D", sydney: "#2E67B1", melbourne: "#0F8C8C" };

function pivot<T extends { city: string }>(rows: T[], key: keyof T, value: keyof T) {
  const out = new Map<string | number, Record<string, unknown>>();
  rows.forEach((r) => {
    const k = r[key] as unknown as string | number;
    if (!out.has(k)) out.set(k, { [key as string]: k });
    out.get(k)![r.city] = r[value];
  });
  return [...out.values()];
}

export function Compare() {
  const { data, error, loading } = useFetch<Data>("/api/compare");
  const modes = ["all", "bus", "train", "metro", "tram"];
  return (
    <>
      <header className="page-head">
        <h1>City against city</h1>
        <p className="lede">The same measure everywhere: an arrival counts as on time if it's between 1 minute early and
          5 minutes late. Official targets differ by city and mode, so these won't match published figures exactly.</p>
      </header>
      {error && <Note kind="error">{error}</Note>}
      {loading && !data && <Loading what="comparison" />}
      {data && (
        <>
          <div className="table-wrap">
            <table className="compare">
              <thead><tr><th scope="col">Last 7 days</th>{CITIES.map((c) => <th key={c.id} scope="col">{c.name}</th>)}</tr></thead>
              <tbody>
                {modes.map((m) => {
                  const cells = CITIES.map((c) => data.summary.find((s) => s.city === c.id && s.mode === m));
                  if (cells.every((x) => !x || x.events < 50)) return null;
                  return (
                    <tr key={m}>
                      <th scope="row">{MODE_NAMES[m]}</th>
                      {cells.map((s, i) => (
                        <td key={i}>{s && s.events >= 50 ? (
                          <><b>{pct(s.on_time_pct)}</b><OnTimeBar onTime={s.on_time_pct} late={s.late_pct} early={s.early_pct} />
                            <small className="muted">typical {mins(s.median_delay_min)}</small></>
                        ) : <span className="muted">–</span>}</td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <h2 className="section-title">Through a weekday</h2>
          <p className="muted small">Share of arrivals on time by hour of day, all modes, last 28 days.</p>
          <div className="chart">
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={pivot(data.weekday_hourly, "local_hour", "on_time_pct")} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
                <CartesianGrid stroke="#D9DFE4" vertical={false} />
                <XAxis dataKey="local_hour" tickFormatter={(h) => hourLabel(Number(h))} tick={{ fontSize: 12 }} />
                <YAxis domain={["dataMin - 5", 100]} unit="%" tick={{ fontSize: 12 }} allowDecimals={false} />
                <Tooltip labelFormatter={(h) => hourLabel(Number(h))} formatter={(v, n) => [`${v}%`, CITIES.find((c) => c.id === n)?.name ?? n]} />
                <Legend formatter={(n) => CITIES.find((c) => c.id === n)?.name ?? n} />
                {CITIES.map((c) => <Line key={c.id} dataKey={c.id} stroke={CITY_COLORS[c.id]} strokeWidth={2.5} dot={false} connectNulls />)}
              </LineChart>
            </ResponsiveContainer>
          </div>

          {new Set(data.daily.map((d) => d.service_date)).size > 1 && (
            <>
              <h2 className="section-title">Day by day</h2>
              <div className="chart">
                <ResponsiveContainer width="100%" height={260}>
                  <LineChart data={pivot(data.daily, "service_date", "on_time_pct")} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
                    <CartesianGrid stroke="#D9DFE4" vertical={false} />
                    <XAxis dataKey="service_date" tickFormatter={(d) => shortDate(String(d))} tick={{ fontSize: 12 }} />
                    <YAxis domain={["dataMin - 5", 100]} unit="%" tick={{ fontSize: 12 }} allowDecimals={false} />
                    <Tooltip labelFormatter={(d) => shortDate(String(d))} formatter={(v, n) => [`${v}%`, CITIES.find((c) => c.id === n)?.name ?? n]} />
                    <Legend formatter={(n) => CITIES.find((c) => c.id === n)?.name ?? n} />
                    {CITIES.map((c) => <Line key={c.id} dataKey={c.id} stroke={CITY_COLORS[c.id]} strokeWidth={2.5} dot={{ r: 3 }} connectNulls />)}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </>
          )}
        </>
      )}
    </>
  );
}
