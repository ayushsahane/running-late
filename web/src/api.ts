export type CityId = "adelaide" | "sydney" | "melbourne";
export const CITIES: { id: CityId; name: string; center: [number, number]; zoom: number }[] = [
  { id: "adelaide", name: "Adelaide", center: [-34.9285, 138.6007], zoom: 11 },
  { id: "sydney", name: "Sydney", center: [-33.8688, 151.2093], zoom: 11 },
  { id: "melbourne", name: "Melbourne", center: [-37.8136, 144.9631], zoom: 11 },
];
export const cityName = (id: string) => CITIES.find((c) => c.id === id)?.name ?? id;

export interface Metrics {
  events: number;
  on_time_pct: number;
  late_pct: number;
  early_pct: number;
  median_delay_min: number;
  p90_delay_min: number;
  avg_delay_min?: number;
}
export interface RouteRow extends Metrics {
  route_id: string;
  route_name: string;
  route_long_name: string | null;
  mode: string;
  route_color: string | null;
}
export interface CitySummary extends Metrics { city: string; mode: string; since: string; latest_event: string }
export interface Overview {
  updated_at: string | null;
  cities: {
    city: CityId;
    name: string;
    all: CitySummary | null;
    modes: CitySummary[];
    worst_routes: RouteRow[];
    feeds: { feeds: number; feeds_ok: number; last_success: string } | null;
  }[];
}
export interface League { routes: RouteRow[]; modes: string[]; ranked: number; too_few: number }
export interface RouteCard {
  summary: RouteRow & { is_ranked: boolean };
  daily: (Metrics & { service_date: string; trips_seen: number | null; trips_reported_cancelled: number | null })[];
  patterns: (Metrics & { day_type: string; local_hour: number })[];
  rank: { better_than_this: number; ranked: number };
}
export interface Compare {
  summary: CitySummary[];
  daily: { city: string; service_date: string; events: number; on_time_pct: number; typical_delay_min: number }[];
  weekday_hourly: { city: string; local_hour: number; events: number; on_time_pct: number; typical_delay_min: number }[];
}
export interface Vehicle {
  route_id: string; route_name: string; route_color: string | null; mode: string; headsign: string | null;
  stop_name: string | null; lat: number; lon: number; delay_s: number | null; snapshot_ts: string;
}
export interface Live { count: number; vehicles: Vehicle[]; snapshot: string | null }
export interface Feed {
  city: string; feed_id: string; last_success: string | null; last_error: string | null; status: "ok" | "degraded" | "down";
  minutes_since_success: number | null; fetches_24h: number; successes_24h: number; success_pct_24h: number | null;
  avg_latency_ms_24h: number | null; avg_rows_24h: number | null;
}
export interface Status {
  feeds: Feed[];
  quality: { city: string; feed_id: string; service_date: string; observations: number; delay_known_pct: number;
             trip_match_pct: number; route_match_pct: number; suspect_delays: number }[];
  dbt_runs: { finished_at: string; models: number; models_ok: number; tests: number; tests_passed: number;
              tests_warned: number; tests_failed: number; failures: string | null; elapsed_s: number }[];
  cache: { loaded_at: string | null; refresh_minutes: number; last_error: string | null };
}

export async function get<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try { detail = (await res.json()).detail ?? detail; } catch { /* not json */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

// ---- Journey ----
export interface JourneyStop {
  stop_id: string; stop_code: string | null; stop_name: string; routes: string; n_routes?: number; lat: number; lon: number;
}
export interface JourneyChoice {
  route_name: string; route_color: string | null; mode: string; headsign: string | null;
  board: string; arrive: string; usually: string | null; bad_day: string | null;
  on_time_pct: number | null; early_pct: number | null; basis: "stop" | "route_hour" | "route" | null; events: number;
}
export interface JourneyPlan {
  from: JourneyStop; to: JourneyStop; day_type: string; walk_m: number;
  options: {
    route_id: string; route_name: string; route_long_name: string | null; mode: string; route_color: string | null;
    headsign: string | null; board_stop: string; board_stop_id: string; board_walk_m: number;
    alight_stop: string; alight_stop_id: string; alight_walk_m: number; ride_min: number; trips: number;
  }[];
  departures: (JourneyChoice & { pattern_id: string; typical_late_min: number | null; bad_day_late_min: number | null })[];
  hourly: { hour: number; departures: number; on_time_pct: number; typical_late_min: number; bad_day_late_min: number }[];
  plan: {
    arrive_by: string; timetable_choice: JourneyChoice | null; reliable_choice: JourneyChoice | null;
    extra_min: number | null; has_data: boolean;
  } | null;
}

// ---- Ask ----
export interface AskResult {
  question: string; answer: string; sql: string | null; columns: string[]; rows: (string | number | boolean | null)[][];
  chart: { type: "bar" | "line" | "none"; x?: string; y?: string[]; title?: string };
  truncated: boolean; elapsed_s: number; model: string; cached?: boolean;
}

export async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const d = (await res.json()).detail;
      detail = typeof d === "string" ? d : Array.isArray(d) ? "Ask a question between 4 and 300 characters." : detail;
    } catch { /* not json */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}
