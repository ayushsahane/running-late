import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cityName, type RouteCard as Card } from "../api";
import { Loading, Note, OnTimeBar, RouteBullet } from "../components/ui";
import { MODE_NAMES, delayColor, hourLabel, int, mins, pct, shortDate } from "../format";
import { useFetch } from "../useFetch";

const DAY_TYPES = [["weekday", "Weekdays"], ["saturday", "Saturday"], ["sunday", "Sunday"]] as const;

export function RouteCard({ city, routeId }: { city: string; routeId: string }) {
  const { data, error, loading } = useFetch<Card>(`/api/route?city=${city}&route_id=${encodeURIComponent(routeId)}`);
  if (error) return <><BackLink /><Note kind="error">{error}</Note></>;
  if (loading || !data) return <><BackLink /><Loading what="route" /></>;
  const s = data.summary;
  const hours = Array.from(new Set(data.patterns.map((p) => p.local_hour))).sort((a, b) => a - b);
  const cell = (day: string, h: number) => data.patterns.find((p) => p.day_type === day && p.local_hour === h);
  const worst = [...data.patterns].filter((p) => p.events >= 10).sort((a, b) => b.median_delay_min - a.median_delay_min)[0];

  return (
    <>
      <BackLink />
      <header className="page-head route-head">
        <RouteBullet name={s.route_name} mode={s.mode} color={s.route_color} />
        <div>
          <h1>{s.route_long_name ?? `Route ${s.route_name}`}</h1>
          <p className="lede">{MODE_NAMES[s.mode] ?? s.mode} in {cityName(city)}.
            {s.is_ranked && <> Ranked {data.rank.better_than_this} of {data.rank.ranked} for punctuality this week.</>}</p>
        </div>
      </header>

      <section className="route-summary">
        <p className="city-figure"><span>{pct(s.on_time_pct)}</span> on time in the last 7 days</p>
        <OnTimeBar onTime={s.on_time_pct} late={s.late_pct} early={s.early_pct} />
        <dl className="facts">
          <div><dt>Typical delay</dt><dd>{mins(s.median_delay_min)}</dd></div>
          <div><dt>Worst 10% of arrivals</dt><dd>{mins(s.p90_delay_min)} or more</dd></div>
          <div><dt>More than 5 min late</dt><dd>{pct(s.late_pct)}</dd></div>
          <div><dt>Arrivals observed</dt><dd>{int(s.events)}</dd></div>
        </dl>
        {worst && worst.median_delay_min >= 2 ? (
          <p className="callout">Worst time to rely on it: <strong>{DAY_TYPES.find((d) => d[0] === worst.day_type)?.[1]} around {hourLabel(worst.local_hour)}</strong>,
            typically {mins(worst.median_delay_min)}. Allow extra time then.</p>
        ) : data.patterns.length > 0 && (
          <p className="callout">No hour stands out: at every time observed so far, this route typically runs within 2 minutes of the timetable.</p>
        )}
      </section>

      <section>
        <h2 className="section-title">When it runs late</h2>
        <p className="muted small">Typical delay by hour, last 28 days. Empty squares mean no observations yet.</p>
        <div className="heatmap" style={{ gridTemplateColumns: `6rem repeat(${hours.length}, minmax(1.6rem, 1fr))` }}>
          <span />
          {hours.map((h) => <span key={h} className="hm-hour">{h % 3 === 0 ? hourLabel(h) : ""}</span>)}
          {DAY_TYPES.map(([day, label]) => (
            <Row key={day} label={label} cells={hours.map((h) => cell(day, h))} hours={hours} />
          ))}
        </div>
      </section>

      {data.daily.length > 1 && (
        <section>
          <h2 className="section-title">Day by day</h2>
          <div className="chart">
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={data.daily} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
                <CartesianGrid stroke="#D9DFE4" vertical={false} />
                <XAxis dataKey="service_date" tickFormatter={shortDate} tick={{ fontSize: 12 }} />
                <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12 }} />
                <Tooltip labelFormatter={(d) => shortDate(String(d))} formatter={(v) => [`${v}%`, "On time"]} />
                <Line type="monotone" dataKey="on_time_pct" stroke="#0B8A7A" strokeWidth={2.5} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}
    </>
  );
}

function Row({ label, cells, hours }: { label: string; cells: (Card["patterns"][number] | undefined)[]; hours: number[] }) {
  return (
    <>
      <span className="hm-label">{label}</span>
      {cells.map((c, i) => (
        <span key={i} className="hm-cell" style={{ background: c ? delayColor(c.median_delay_min) : "transparent",
          opacity: c ? Math.min(1, 0.35 + c.events / 60) : 1 }}
          title={c ? `${label} ${hourLabel(hours[i])}: typical ${mins(c.median_delay_min)}, ${pct(c.on_time_pct)} on time (${c.events} arrivals)` : `${label} ${hourLabel(hours[i])}: no data`} />
      ))}
    </>
  );
}

function BackLink() {
  return <p className="back"><a href="#/league">Back to the league</a></p>;
}
