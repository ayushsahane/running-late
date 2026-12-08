import type { ReactNode } from "react";
import { CITIES, type CityId } from "../api";
import { MODE_COLORS, delayColor, delayText, pct } from "../format";

/** Route "bullet" like on a network map: the route name in a rounded badge in its line colour. */
export function RouteBullet({ name, mode, color }: { name: string; mode: string; color?: string | null }) {
  const bg = color && /^[0-9a-f]{6}$/i.test(color) ? `#${color}` : MODE_COLORS[mode] ?? MODE_COLORS.other;
  return <span className="bullet" style={{ background: bg }} title={mode}>{name}</span>;
}

export function DelayChip({ min }: { min: number | null | undefined }) {
  return <span className="delay-chip" style={{ color: delayColor(min) }}>{delayText(min)}</span>;
}

/** On-time share as a bar: teal on time, amber/brick late, violet early. */
export function OnTimeBar({ onTime, late, early }: { onTime: number; late: number; early: number }) {
  return (
    <span className="ontime-bar" role="img" aria-label={`${pct(onTime)} on time, ${pct(late)} late, ${pct(early)} early`}>
      <span style={{ width: `${early}%`, background: "#6B5BC9" }} />
      <span style={{ width: `${onTime}%`, background: "#0B8A7A" }} />
      <span style={{ width: `${late}%`, background: "#C2412D" }} />
    </span>
  );
}

export function CityPicker({ value, onChange }: { value: CityId; onChange: (c: CityId) => void }) {
  return (
    <div className="city-picker" role="tablist" aria-label="City">
      {CITIES.map((c) => (
        <button key={c.id} role="tab" aria-selected={value === c.id} className={value === c.id ? "on" : ""}
          onClick={() => onChange(c.id)}>{c.name}</button>
      ))}
    </div>
  );
}

export function Note({ kind = "info", children }: { kind?: "info" | "error"; children: ReactNode }) {
  return <p className={`note note-${kind}`}>{children}</p>;
}

export function Loading({ what }: { what: string }) {
  return <p className="loading">Loading {what}…</p>;
}

export function Legend() {
  return (
    <ul className="legend" aria-label="Colour key">
      <li><i style={{ background: "#6B5BC9" }} />More than 1 min early</li>
      <li><i style={{ background: "#0B8A7A" }} />On time (up to 5 min late)</li>
      <li><i style={{ background: "#D99A12" }} />5–10 min late</li>
      <li><i style={{ background: "#C2412D" }} />10+ min late</li>
    </ul>
  );
}
