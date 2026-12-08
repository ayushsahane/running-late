import { cityName, type Status as Data } from "../api";
import { Loading, Note } from "../components/ui";
import { ago, int, pct, shortDate } from "../format";
import { useFetch } from "../useFetch";

const STATUS_TEXT = { ok: "Running", degraded: "Patchy", down: "Down" } as const;

export function Status() {
  const { data, error, loading } = useFetch<Data>("/api/status", 120_000);
  const run = data?.dbt_runs[0];
  return (
    <>
      <header className="page-head">
        <h1>Pipeline status</h1>
        <p className="lede">Live feeds are collected every 10 minutes and the warehouse rebuilds every 2 hours, running
          automatic data checks each time. This page shows whether that's working.</p>
      </header>
      {error && <Note kind="error">{error}</Note>}
      {loading && !data && <Loading what="status" />}
      {data && (
        <>
          <section className="status-strip">
            <div>
              <h2>Warehouse</h2>
              {run ? (
                <p><strong className={run.tests_failed ? "bad" : "good"}>
                  {run.tests_failed ? `${run.tests_failed} check${run.tests_failed > 1 ? "s" : ""} failing` : "All checks passing"}</strong><br />
                  Last build {ago(run.finished_at)}: {run.models_ok}/{run.models} models, {run.tests_passed}/{run.tests} checks passed
                  {run.tests_warned > 0 && `, ${run.tests_warned} warning${run.tests_warned > 1 ? "s" : ""}`}.
                  {run.failures && <><br /><span className="muted small">Failing: {run.failures}</span></>}</p>
              ) : <p className="muted">No build recorded yet.</p>}
            </div>
            <div>
              <h2>This website</h2>
              <p>Summary tables refreshed {ago(data.cache.loaded_at)} (every {data.cache.refresh_minutes} min).
                {data.cache.last_error && <><br /><span className="bad small">Last refresh failed: {data.cache.last_error}</span></>}</p>
            </div>
          </section>

          <h2 className="section-title">Live feeds</h2>
          <div className="table-wrap">
            <table className="status">
              <thead><tr><th scope="col">Feed</th><th scope="col">State</th><th scope="col">Last data</th>
                <th scope="col" className="num">Success, 24 h</th><th scope="col" className="num">Trips per fetch</th>
                <th scope="col" className="num">Response time</th></tr></thead>
              <tbody>
                {data.feeds.map((f) => (
                  <tr key={f.feed_id}>
                    <th scope="row">{cityName(f.city)} <span className="muted">{f.feed_id.replace(`${f.city}_`, "").replace("_", " ")}</span></th>
                    <td><span className={`pill pill-${f.status}`}>{STATUS_TEXT[f.status]}</span></td>
                    <td>{ago(f.last_success)}{f.status !== "ok" && f.last_error && <><br /><small className="muted">{f.last_error.slice(0, 90)}</small></>}</td>
                    <td className="num">{pct(f.success_pct_24h)} <small className="muted">({f.successes_24h}/{f.fetches_24h})</small></td>
                    <td className="num">{int(f.avg_rows_24h)}</td>
                    <td className="num">{f.avg_latency_ms_24h == null ? "–" : `${int(f.avg_latency_ms_24h)} ms`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {data.quality.length > 0 && (
            <>
              <h2 className="section-title">Data quality</h2>
              <p className="muted small">How much of each feed could be measured. Delays outside −30 to +120 minutes are treated as feed errors and left out.</p>
              <div className="table-wrap">
                <table className="status">
                  <thead><tr><th scope="col">Feed</th><th scope="col">Day</th><th scope="col" className="num">Observations</th>
                    <th scope="col" className="num">Delay known</th><th scope="col" className="num">Matched to timetable</th>
                    <th scope="col" className="num">Suspect delays</th></tr></thead>
                  <tbody>
                    {data.quality.map((q) => (
                      <tr key={q.feed_id + q.service_date}>
                        <th scope="row">{cityName(q.city)} <span className="muted">{q.feed_id.replace(`${q.city}_`, "").replace("_", " ")}</span></th>
                        <td>{shortDate(q.service_date)}</td>
                        <td className="num">{int(q.observations)}</td>
                        <td className="num">{pct(q.delay_known_pct)}</td>
                        <td className="num">{pct(Math.max(q.trip_match_pct, q.route_match_pct))}</td>
                        <td className="num">{int(q.suspect_delays)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </>
  );
}
