import { useEffect, useState } from "react";

export type Route =
  | { page: "pulse" } | { page: "league" } | { page: "compare" } | { page: "status" } | { page: "ask" }
  | { page: "journey"; from?: string; to?: string; day?: string; by?: string }
  | { page: "route"; city: string; routeId: string };

export function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  if (parts[0] === "route" && parts[1] && parts[2]) return { page: "route", city: parts[1], routeId: parts.slice(2).join("/") };
  if (parts[0] === "journey") {
    const [, from, to, day, by] = parts;
    return { page: "journey", from: from || undefined, to: to || undefined, day: day || undefined, by: by || undefined };
  }
  if (parts[0] === "league" || parts[0] === "compare" || parts[0] === "status" || parts[0] === "ask") return { page: parts[0] };
  return { page: "pulse" };
}

export const href = (r: Route) =>
  r.page === "route" ? `#/route/${encodeURIComponent(r.city)}/${encodeURIComponent(r.routeId)}` : `#/${r.page}`;

/** #/journey/<from>/<to>/<day>/<hhmm> (empty segments allowed while stops are being picked) */
export const journeyHref = (j: { from: string; to: string; day: string; by: string }) =>
  `#/journey/${encodeURIComponent(j.from)}/${encodeURIComponent(j.to)}/${j.day}/${j.by}`;

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const on = () => {
      const next = parse(window.location.hash);
      setRoute((prev) => {
        // changing the journey form shouldn't jump the page back to the top
        if (!(prev.page === "journey" && next.page === "journey")) window.scrollTo(0, 0);
        return next;
      });
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}
