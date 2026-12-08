import { useState } from "react";
import type { CityId, League as LeagueData } from "../api";
import { CityPicker, Loading, Note, OnTimeBar, RouteBullet } from "../components/ui";
import { MODE_NAMES, int, mins, pct } from "../format";
import { href } from "../router";
import { useFetch } from "../useFetch";

export function League() {
  const [city, setCity] = useState<CityId>("adelaide");
  const [mode, setMode] = useState("all");
  const [order, setOrder] = useState<"worst" | "best">("worst");
  const { data, error, loading } = useFetch<LeagueData>(`/api/league?city=${city}&mode=${mode}&order=${order}&limit=40`);

  return (
    <>
      <header className="page-head">
        <h1>Route league</h1>
        <p className="lede">Every route with at least 30 observed arrivals in the last 7 days, ranked by the share that arrived
          between 1 minute early and 5 minutes late.</p>
      </header>
      <div className="filters">
        <CityPicker value={city} onChange={(c) => { setCity(c); setMode("all"); }} />
        <label>Mode
          <select value={mode} onChange={(e) => setMode(e.target.value)}>
            <option value="all">All modes</option>
            {data?.modes.map((m) => <option key={m} value={m}>{MODE_NAMES[m] ?? m}</option>)}
          </select>
        </label>
        <div className="toggle" role="group" aria-label="Order">
          <button className={order === "worst" ? "on" : ""} onClick={() => setOrder("worst")}>Least punctual first</button>
          <button className={order === "best" ? "on" : ""} onClick={() => setOrder("best")}>Most punctual first</button>
        </div>
      </div>
      {error && <Note kind="error">{error}</Note>}
      {loading && !data && <Loading what="routes" />}
      {data && (
        <>
          <div className="table-wrap">
            <table className="league">
              <thead>
                <tr><th scope="col">Route</th><th scope="col" className="wide">On time</th>
                  <th scope="col" className="num">Typical delay</th><th scope="col" className="num">Worst 10%</th>
                  <th scope="col" className="num">Arrivals</th></tr>
              </thead>
              <tbody>
                {data.routes.map((r) => (
                  <tr key={r.route_id}>
                    <td>
                      <a className="route-link" href={href({ page: "route", city, routeId: r.route_id })}>
                        <RouteBullet name={r.route_name} mode={r.mode} color={r.route_color} />
                        <span className="truncate">{r.route_long_name ?? MODE_NAMES[r.mode]}</span>
                      </a>
                    </td>
                    <td className="wide"><span className="bar-cell"><OnTimeBar onTime={r.on_time_pct} late={r.late_pct} early={r.early_pct} />
                      <b>{pct(r.on_time_pct)}</b></span></td>
                    <td className="num">{mins(r.median_delay_min)}</td>
                    <td className="num">{mins(r.p90_delay_min)}</td>
                    <td className="num muted">{int(r.events)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted small">{data.ranked} {data.ranked === 1 ? "route" : "routes"} ranked{data.too_few > 0 && `; ${data.too_few} more ${data.too_few === 1 ? "has" : "have"} too few observations so far`}.
            Arrivals are sampled every 10 minutes, so each figure is an estimate that sharpens as data builds up.</p>
        </>
      )}
    </>
  );
}
