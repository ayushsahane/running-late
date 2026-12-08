import { useState } from "react";
import { CITIES, type CityId, type Live, type Overview } from "../api";
import { LiveMap } from "../components/LiveMap";
import { CityPicker, DelayChip, Legend, Loading, Note, OnTimeBar, RouteBullet } from "../components/ui";
import { MODE_NAMES, ago, mins, pct, shortDate } from "../format";
import { href } from "../router";
import { useFetch } from "../useFetch";

export function Pulse() {
  const [city, setCity] = useState<CityId>("adelaide");
  const meta = CITIES.find((c) => c.id === city)!;
  const live = useFetch<Live>(`/api/live?city=${city}`, 120_000);
  const overview = useFetch<Overview>("/api/overview", 300_000);
  const latest = [...(live.data?.vehicles ?? [])]
    .filter((v) => v.delay_s != null)
    .sort((a, b) => (b.delay_s ?? 0) - (a.delay_s ?? 0))
    .slice(0, 8);
  const vehicles = live.data?.vehicles ?? [];
  const onTimeNow = vehicles.length
    ? Math.round((100 * vehicles.filter((v) => v.delay_s != null && v.delay_s / 60 >= -1 && v.delay_s / 60 < 5).length) / vehicles.length)
    : null;

  return (
    <>
      <header className="hero">
        <h1>Running Late</h1>
        <p className="lede">How reliable is public transport in Adelaide, Sydney and Melbourne? Every bus, train and tram,
          checked every 10 minutes against the timetable.</p>
      </header>

      <section className="pulse" aria-label="Live">
        <div className="pulse-head">
          <CityPicker value={city} onChange={setCity} />
          <p className="pulse-now">
            {live.loading && !live.data ? "Finding vehicles…" :
              vehicles.length ? <>{vehicles.length.toLocaleString("en-AU")} services running in {meta.name}
                {onTimeNow != null && <>, <strong>{onTimeNow}% on time</strong></>}. Updated {ago(live.data?.snapshot)}.</> :
                `No live services in ${meta.name} right now (late night, or the feed is quiet).`}
          </p>
        </div>
        <div className="pulse-body">
          <div className="map-wrap">
            <LiveMap vehicles={vehicles} center={meta.center} zoom={meta.zoom} />
            <Legend />
          </div>
          <aside className="board" aria-label="Running latest right now">
            <h2>Running latest right now</h2>
            {live.error && <Note kind="error">{live.error}</Note>}
            {!live.error && latest.length === 0 && !live.loading && <p className="muted">Nothing is running late. Check back in peak hour.</p>}
            <ol>
              {latest.map((v, i) => (
                <li key={i}>
                  <a href={href({ page: "route", city, routeId: v.route_id })}>
                    <RouteBullet name={v.route_name} mode={v.mode} color={v.route_color} />
                    <span className="board-where">
                      <span>{v.headsign ? `to ${v.headsign}` : MODE_NAMES[v.mode] ?? v.mode}</span>
                      {v.stop_name && <small>near {v.stop_name}</small>}
                    </span>
                    <DelayChip min={(v.delay_s ?? 0) / 60} />
                  </a>
                </li>
              ))}
            </ol>
          </aside>
        </div>
      </section>

      <section aria-label="Last 7 days by city">
        <h2 className="section-title">The last 7 days</h2>
        {overview.error && <Note kind="error">{overview.error}</Note>}
        {overview.loading && !overview.data && <Loading what="city summaries" />}
        <div className="cities">
          {overview.data?.cities.map((c) => (
            <article key={c.city} className="city">
              <h3>{c.name}</h3>
              {c.all ? (
                <>
                  <p className="city-figure"><span>{pct(c.all.on_time_pct)}</span> of stops reached on time</p>
                  <OnTimeBar onTime={c.all.on_time_pct} late={c.all.late_pct} early={c.all.early_pct} />
                  <p className="muted small">Typical delay {mins(c.all.median_delay_min)}; 1 in 10 is {mins(c.all.p90_delay_min)} or worse.
                    Based on {c.all.events.toLocaleString("en-AU")} arrivals since {shortDate(c.all.since)}.</p>
                  <table className="mini">
                    <tbody>
                      {c.modes.filter((m) => m.events >= 50).map((m) => (
                        <tr key={m.mode}><th scope="row">{MODE_NAMES[m.mode] ?? m.mode}</th><td>{pct(m.on_time_pct)}</td>
                          <td className="muted">{mins(m.median_delay_min)}</td></tr>
                      ))}
                    </tbody>
                  </table>
                  {c.worst_routes.length > 0 && (
                    <>
                      <h4>Least punctual routes</h4>
                      <ul className="worst">
                        {c.worst_routes.map((r) => (
                          <li key={r.route_id}>
                            <a href={href({ page: "route", city: c.city, routeId: r.route_id })}>
                              <RouteBullet name={r.route_name} mode={r.mode} color={r.route_color} />
                              <span className="truncate">{r.route_long_name ?? MODE_NAMES[r.mode]}</span>
                              <span>{pct(r.on_time_pct)}</span>
                            </a>
                          </li>
                        ))}
                      </ul>
                    </>
                  )}
                </>
              ) : <p className="muted">Not enough data yet. Check back after the next warehouse build.</p>}
            </article>
          ))}
        </div>
      </section>
    </>
  );
}
