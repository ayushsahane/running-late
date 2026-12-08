import { useEffect, useId, useRef, useState } from "react";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { get, type JourneyChoice, type JourneyPlan, type JourneyStop } from "../api";
import { Loading, Note, RouteBullet } from "../components/ui";
import { delayColor, hourLabel, int, pct } from "../format";
import { journeyHref } from "../router";
import { useFetch } from "../useFetch";

const DAYS = [["weekday", "Weekday"], ["saturday", "Saturday"], ["sunday", "Sunday"]] as const;
type Day = (typeof DAYS)[number][0];

function todayType(): Day {
  const dow = new Date().toLocaleDateString("en-AU", { weekday: "short", timeZone: "Australia/Adelaide" });
  return dow === "Sat" ? "saturday" : dow === "Sun" ? "sunday" : "weekday";
}

interface Props { from?: string; to?: string; day?: string; by?: string }

export function Journey({ from, to, day, by }: Props) {
  const [fromStop, setFrom] = useState<JourneyStop | null>(null);
  const [toStop, setTo] = useState<JourneyStop | null>(null);
  const dayType: Day = DAYS.some((d) => d[0] === day) ? (day as Day) : todayType();
  const arriveBy = by && /^\d{4}$/.test(by) ? `${by.slice(0, 2)}:${by.slice(2)}` : "09:00";

  // keep everything in the address bar so a journey can be bookmarked or shared
  const go = (p: Partial<{ from: string; to: string; day: string; by: string }>) => {
    window.location.hash = journeyHref({ from: from ?? "", to: to ?? "", day: dayType, by: arriveBy.replace(":", ""), ...p });
  };

  const ready = from && to && from !== to;
  const { data, error, loading } = useFetch<JourneyPlan>(
    ready ? `/api/journey?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}&day=${dayType}&arrive_by=${arriveBy}` : null);

  // names for stops that came from a shared link
  useEffect(() => { if (data) { setFrom(data.from); setTo(data.to); } }, [data]);

  return (
    <>
      <header className="page-head">
        <h1>Will I make it?</h1>
        <p className="lede">The timetable says when your bus should arrive. Four weeks of live data say how late it
          really runs at that hour. Pick two Adelaide stops and the time you need to be there.</p>
      </header>

      <form className="journey-form" onSubmit={(e) => e.preventDefault()}>
        <StopPicker label="From" value={fromStop?.stop_id === from ? fromStop : null} placeholder="e.g. Tyson St"
          onPick={(s) => { setFrom(s); go({ from: s.stop_id }); }} />
        <button type="button" className="swap" aria-label="Swap stops" disabled={!from || !to}
          onClick={() => { setFrom(toStop); setTo(fromStop); go({ from: to, to: from }); }}>⇅</button>
        <StopPicker label="To" value={toStop?.stop_id === to ? toStop : null} placeholder="e.g. North Tce"
          onPick={(s) => { setTo(s); go({ to: s.stop_id }); }} />
        <div className="journey-when">
          <label className="field">
            <span>Arrive by</span>
            <input type="time" value={arriveBy} step={300} required
              onChange={(e) => e.target.value && go({ by: e.target.value.replace(":", "") })} />
          </label>
          <div className="toggle" role="group" aria-label="Day">
            {DAYS.map(([d, label]) => (
              <button key={d} type="button" className={d === dayType ? "on" : ""} aria-pressed={d === dayType}
                onClick={() => go({ day: d })}>{label}</button>
            ))}
          </div>
        </div>
      </form>

      {from && to && from === to && <Note kind="error">Pick two different stops.</Note>}
      {error && <Note kind="error">{error}</Note>}
      {ready && loading && <Loading what="your journey" />}
      {ready && data && !loading && <Result plan={data} />}
      {!ready && <p className="muted small">Direct trips only, within {300} m of each stop, using Adelaide Metro's current timetable.</p>}
    </>
  );
}

function Result({ plan }: { plan: JourneyPlan }) {
  if (plan.options.length === 0) {
    return <Note>No direct bus, train or tram runs from {plan.from.stop_name} to {plan.to.stop_name}. This page only covers
      journeys without a change (stops within {plan.walk_m} m of each count).</Note>;
  }
  const p = plan.plan!;
  const dayName = DAYS.find((d) => d[0] === plan.day_type)?.[1].toLowerCase();
  return (
    <>
      <Answer p={p} dayName={dayName ?? ""} />
      {p.timetable_choice && (
        <section className="strips" aria-label="Timetable bus compared with the reliable bus">
          {(() => {
            const both = [p.timetable_choice, p.extra_min !== 0 ? p.reliable_choice : null].filter(Boolean) as JourneyChoice[];
            const axis = stripAxis(both, p.arrive_by);
            return both.map((c, i) => <Strip key={i} label={i === 0 ? "Timetable says" : "Reliable choice"} c={c} by={p.arrive_by} axis={axis} />);
          })()}
          <ul className="legend">
            <li><i className="key-ride" />Scheduled ride</li>
            <li><i className="key-usual" />Usually arrives by</li>
            <li><i className="key-bad" />1 day in 10 arrives this late</li>
          </ul>
        </section>
      )}

      <h2 className="section-title">How you can get there</h2>
      <ul className="options">
        {plan.options.map((o) => (
          <li key={`${o.route_id}-${o.board_stop_id}-${o.alight_stop_id}`}>
            <RouteBullet name={o.route_name} mode={o.mode} color={o.route_color} />
            <div>
              <strong>{o.headsign ? `Towards ${o.headsign}` : o.route_long_name ?? `Route ${o.route_name}`}</strong>
              <span>Board at {o.board_stop}{o.board_walk_m > 20 && ` (${Math.round(o.board_walk_m)} m from your stop)`}</span>
              <span>Get off at {o.alight_stop}{o.alight_walk_m > 20 && ` (${Math.round(o.alight_walk_m)} m away)`}</span>
            </div>
            <dl>
              <div><dt>Ride</dt><dd>{o.ride_min} min</dd></div>
              <div><dt>Trips {dayName === "weekday" ? "each weekday" : `on ${dayName}`}</dt><dd>{o.trips}</dd></div>
            </dl>
          </li>
        ))}
      </ul>

      {plan.departures.length > 0 && (
        <>
          <h2 className="section-title">Buses arriving around {p.arrive_by}</h2>
          <div className="table-wrap">
            <table className="league departures">
              <thead>
                <tr><th>Leaves</th><th>Route</th><th className="num">Timetabled arrival</th><th className="num">Usually</th>
                  <th className="num">On a bad day</th><th className="num">On time</th></tr>
              </thead>
              <tbody>
                {plan.departures.map((d) => {
                  const pick = p.reliable_choice?.board === d.board && p.reliable_choice?.route_name === d.route_name;
                  const tt = p.timetable_choice?.board === d.board && p.timetable_choice?.route_name === d.route_name;
                  return (
                    <tr key={`${d.board}-${d.route_name}-${d.pattern_id}`} className={pick ? "row-pick" : tt ? "row-tt" : ""}>
                      <td><b>{d.board}</b>{pick && <span className="tag">catch this</span>}{tt && !pick && <span className="tag tag-quiet">timetable pick</span>}</td>
                      <td><RouteBullet name={d.route_name} mode={d.mode} color={d.route_color} /></td>
                      <td className="num">{d.arrive}</td>
                      <td className="num" style={{ color: delayColor(d.typical_late_min) }}>{d.usually ?? "–"}</td>
                      <td className="num" style={{ color: delayColor(d.bad_day_late_min) }}>{d.bad_day ?? "–"}</td>
                      <td className="num">{pct(d.on_time_pct)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}

      {plan.hourly.length > 1 && (
        <section>
          <h2 className="section-title">Through the day</h2>
          <p className="muted small">How late these routes reach {plan.to.stop_name}, by arrival hour ({dayName}s, last 28 days).</p>
          <div className="chart">
            <ResponsiveContainer width="100%" height={240}>
              <ComposedChart data={plan.hourly} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
                <CartesianGrid stroke="#D9DFE4" vertical={false} />
                <XAxis dataKey="hour" tickFormatter={hourLabel} tick={{ fontSize: 12 }} />
                <YAxis unit=" min" tick={{ fontSize: 12 }} />
                <Tooltip labelFormatter={(h) => hourLabel(Number(h))}
                  formatter={(v, name) => [`${v} min`, name === "typical_late_min" ? "Typically late" : "1 day in 10"]} />
                <Bar dataKey="typical_late_min" fill="#D99A12" radius={[3, 3, 0, 0]} />
                <Line type="monotone" dataKey="bad_day_late_min" stroke="#C2412D" strokeWidth={2.5} dot={{ r: 3 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}
      <Basis c={p.reliable_choice ?? p.timetable_choice} stop={plan.to.stop_name} />
    </>
  );
}

function Answer({ p, dayName }: { p: NonNullable<JourneyPlan["plan"]>; dayName: string }) {
  const tt = p.timetable_choice, ok = p.reliable_choice;
  if (!tt) {
    return <section className="answer"><h2>No direct trip gets you there by {p.arrive_by} on a {dayName}.</h2>
      <p>Try a later arrival time or another day.</p></section>;
  }
  if (!p.has_data || !ok) {
    return (
      <section className="answer">
        <h2>The timetable says catch the {tt.board} {tt.route_name}.</h2>
        <p>{p.has_data ? `Even the earliest bus in range can't be counted on to arrive by ${p.arrive_by}. Leave earlier than shown.`
          : "There isn't enough live data for these routes yet to say how reliable it is. Check back in a few days."}</p>
      </section>
    );
  }
  if (p.extra_min === 0) {
    return (
      <section className="answer answer-good">
        <h2>Catch the {ok.board} {ok.route_name}. The timetable is right.</h2>
        <p>It's due at {ok.arrive} and even on a bad day (1 in 10) arrives by {ok.bad_day}, before your {p.arrive_by}.</p>
      </section>
    );
  }
  return (
    <section className="answer">
      <h2>Catch the {ok.board} {ok.route_name}, not the {tt.board}.</h2>
      <p>The timetable's {tt.board} {tt.route_name} is due at {tt.arrive}, but on a bad day it arrives {tt.bad_day ?? "late"}.
        {p.extra_min != null && p.extra_min > 60
          ? <> The bus before it that reliably makes it leaves {duration(p.extra_min)} earlier, so the {tt.board} is a gamble
            and the {ok.board} is the safe bet.</>
          : <> Leaving {p.extra_min} min earlier gets you there by {p.arrive_by} 9 days in 10.</>}</p>
    </section>
  );
}

const toMin = (t: string) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };

/** One time axis shared by every strip, so the two trips can be compared by eye. */
function stripAxis(cs: JourneyChoice[], by: string): [number, number] {
  const target = toMin(by);
  const lo = Math.min(...cs.map((c) => toMin(c.board)), target - 10) - 5;
  const hi = Math.max(...cs.map((c) => toMin(c.bad_day ?? c.usually ?? c.arrive)), target) + 8;
  return [lo, hi];
}

/** One trip drawn as a line on the time axis, its lateness running past the scheduled stop. */
function Strip({ label, c, by, axis: [start, end] }: { label: string; c: JourneyChoice; by: string; axis: [number, number] }) {
  const target = toMin(by);
  const board = toMin(c.board), arrive = toMin(c.arrive);
  const usual = Math.max(c.usually ? toMin(c.usually) : arrive, arrive);
  const bad = Math.max(c.bad_day ? toMin(c.bad_day) : usual, usual);
  const span = end - start;
  const x = (m: number) => `${((m - start) / span) * 100}%`;
  const w = (a: number, b: number) => `${(Math.max(b - a, 0) / span) * 100}%`;
  const apart = (a: number, b: number) => Math.abs(a - b) / span > 0.07;   // room for two labels?
  const late = bad > target;
  return (
    <div className="strip">
      <p className="strip-label"><b>{label}:</b> {c.board} {c.route_name}{c.headsign ? ` towards ${c.headsign}` : ""}</p>
      <div className="strip-track" role="img"
        aria-label={`Leaves ${c.board}, due ${c.arrive}, usually arrives ${c.usually ?? c.arrive}, on a bad day ${c.bad_day ?? c.arrive}. Arrive-by time ${by}.`}>
        <span className="seg-ride" style={{ left: x(board), width: w(board, arrive) }} />
        <span className="seg-usual" style={{ left: x(arrive), width: w(arrive, usual) }} />
        <span className="seg-bad" style={{ left: x(usual), width: w(usual, bad) }} />
        <span className="dot" style={{ left: x(board) }} />
        <span className="dot" style={{ left: x(arrive) }} />
        <span className={`deadline ${late ? "missed" : ""}`} style={{ left: x(target) }}><em>by {by}</em></span>
        <span className="tick" style={{ left: x(board) }}>{c.board}</span>
        {apart(arrive, board) && <span className="tick" style={{ left: x(arrive) }}>{c.arrive}</span>}
        {c.bad_day && apart(bad, arrive) && apart(bad, board) && <span className="tick tick-bad" style={{ left: x(bad) }}>{c.bad_day}</span>}
      </div>
    </div>
  );
}

function Basis({ c, stop }: { c: JourneyChoice | null | undefined; stop: string }) {
  if (!c?.basis) return null;
  const text = c.basis === "stop" ? `${int(c.events)} observed arrivals at and near ${stop} around that hour`
    : c.basis === "route_hour" ? `this route's punctuality around that hour (${int(c.events)} arrivals; too few at your stop yet)`
      : `this route's overall punctuality this week (${int(c.events)} arrivals)`;
  return (
    <p className="muted small basis">Reliability is based on {text}. "On a bad day" is the 90th percentile of lateness.
      {c.early_pct != null && c.early_pct >= 10 && <> This route leaves early {pct(c.early_pct)} of the time, so be at the stop a couple of minutes ahead.</>}
    </p>
  );
}

const duration = (m: number) => (m % 60 === 0 ? `${m / 60} h` : `${Math.floor(m / 60)} h ${m % 60} min`);

/** Accessible search-as-you-type stop field. */
function StopPicker({ label, value, placeholder, onPick }:
  { label: string; value: JourneyStop | null; placeholder: string; onPick: (s: JourneyStop) => void }) {
  const id = useId();
  const [text, setText] = useState("");
  const [hits, setHits] = useState<JourneyStop[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => { if (value) setText(value.stop_name); }, [value]);
  useEffect(() => {
    window.clearTimeout(timer.current);
    if (!open || text.trim().length < 2) { setHits([]); setSearching(false); return; }
    setSearching(true);
    timer.current = window.setTimeout(() => {
      get<JourneyStop[]>(`/api/journey/stops?q=${encodeURIComponent(text.trim())}`)
        .then((h) => { setHits(h); setActive(0); setErr(null); })
        .catch((e: Error) => setErr(e.message))
        .finally(() => setSearching(false));
    }, 200);
    return () => window.clearTimeout(timer.current);
  }, [text, open]);

  const pick = (s: JourneyStop) => { onPick(s); setText(s.stop_name); setOpen(false); };
  return (
    <div className="field stop-picker">
      <label htmlFor={id}>{label}</label>
      <input id={id} role="combobox" aria-expanded={open && hits.length > 0} aria-controls={`${id}-list`}
        aria-autocomplete="list" autoComplete="off" value={text} placeholder={placeholder}
        aria-activedescendant={open && hits[active] ? `${id}-${active}` : undefined}
        onChange={(e) => { setText(e.target.value); setOpen(true); }}
        onFocus={(e) => e.target.select()}
        onBlur={() => window.setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, hits.length - 1)); }
          else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)); }
          else if (e.key === "Enter" && hits[active]) { e.preventDefault(); pick(hits[active]); }
          else if (e.key === "Escape") setOpen(false);
        }} />
      {open && hits.length > 0 && (
        <ul id={`${id}-list`} role="listbox" className="stop-list">
          {hits.map((s, i) => (
            <li key={s.stop_id} id={`${id}-${i}`} role="option" aria-selected={i === active}
              className={i === active ? "active" : ""} onMouseDown={(e) => { e.preventDefault(); pick(s); }}>
              <span>{s.stop_name}{s.stop_code && <small> #{s.stop_code}</small>}</span>
              <small className="truncate">{s.routes}</small>
            </li>
          ))}
        </ul>
      )}
      {open && text.trim().length >= 2 && hits.length === 0 && !err && (
        <p className="stop-empty small" role="status">
          {searching ? "Searching…" : <>No stop is called "{text.trim()}". Stops are named after the road they're on,
            so try the nearest main road (e.g. <b>Anzac Hwy</b>) or the stop number on the sign.</>}
        </p>
      )}
      {err && <p className="small bad">{err}</p>}
    </div>
  );
}
