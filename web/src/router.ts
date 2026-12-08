import { useEffect, useState } from "react";

export type Route =
  | { page: "pulse" } | { page: "league" } | { page: "compare" } | { page: "status" }
  | { page: "route"; city: string; routeId: string };

export function parse(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  if (parts[0] === "route" && parts[1] && parts[2]) return { page: "route", city: parts[1], routeId: parts.slice(2).join("/") };
  if (parts[0] === "league" || parts[0] === "compare" || parts[0] === "status") return { page: parts[0] };
  return { page: "pulse" };
}

export const href = (r: Route) =>
  r.page === "route" ? `#/route/${encodeURIComponent(r.city)}/${encodeURIComponent(r.routeId)}` : `#/${r.page}`;

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parse(window.location.hash));
  useEffect(() => {
    const on = () => { setRoute(parse(window.location.hash)); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}
