export const MODE_COLORS: Record<string, string> = {
  bus: "#2E67B1", train: "#DB7414", metro: "#0F8C8C", tram: "#B8336A", ferry: "#2F8F46", other: "#6B7785",
};
export const MODE_NAMES: Record<string, string> = {
  bus: "Buses", train: "Trains", metro: "Metro", tram: "Trams & light rail", ferry: "Ferries", other: "Other", all: "All modes",
};

/** Lateness scale: early (violet) · on time (teal) · a bit late (amber) · late (brick). */
export function delayColor(min: number | null | undefined): string {
  if (min == null) return "#8A96A3";
  if (min < -1) return "#6B5BC9";
  if (min < 5) return "#0B8A7A";
  if (min < 10) return "#D99A12";
  return "#C2412D";
}

export function delayText(min: number | null | undefined): string {
  if (min == null) return "no data";
  const m = Math.round(min);
  if (Math.abs(min) < 1) return "on time";
  return m > 0 ? `${m} min late` : `${-m} min early`;
}

export const pct = (v: number | null | undefined) => (v == null ? "–" : `${v.toFixed(v >= 99.95 ? 0 : 1)}%`);
export const mins = (v: number | null | undefined) =>
  v == null ? "–" : `${v > 0 ? "+" : ""}${v.toFixed(1)} min`;
export const int = (v: number | null | undefined) => (v == null ? "–" : v.toLocaleString("en-AU"));

export function ago(iso: string | null | undefined): string {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400 * 2) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}

export function shortDate(iso: string): string {
  return new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-AU", { day: "numeric", month: "short" });
}

export function hourLabel(h: number): string {
  const suffix = h < 12 ? "am" : "pm";
  const hh = h % 12 === 0 ? 12 : h % 12;
  return `${hh}${suffix}`;
}
