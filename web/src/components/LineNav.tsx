import type { Route } from "../router";

const STOPS: { page: Route["page"]; label: string; hint: string }[] = [
  { page: "pulse", label: "Pulse", hint: "Live map and today's headline" },
  { page: "journey", label: "Journey", hint: "Will my bus get me there on time?" },
  { page: "league", label: "League", hint: "Best and worst routes" },
  { page: "compare", label: "Compare", hint: "City against city" },
  { page: "ask", label: "Ask", hint: "Ask the data in plain English" },
  { page: "status", label: "Status", hint: "Is the data flowing?" },
];

/** Navigation drawn as a transit line: each section is a stop, the current one is filled. */
export function LineNav({ current }: { current: Route["page"] }) {
  const active = current === "route" ? "league" : current;
  return (
    <nav className="linenav" aria-label="Sections">
      <ol>
        {STOPS.map((s) => (
          <li key={s.page} className={s.page === active ? "here" : ""}>
            <a href={`#/${s.page}`} aria-current={s.page === active ? "page" : undefined} title={s.hint}>
              <span className="stop" aria-hidden="true" />
              <span className="label">{s.label}</span>
            </a>
          </li>
        ))}
      </ol>
    </nav>
  );
}
