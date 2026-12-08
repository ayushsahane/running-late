import { useEffect, useState } from "react";
import { get } from "./api";

export function useFetch<T>(path: string | null, refreshMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    const load = () => {
      get<T>(path)
        .then((d) => { if (alive) { setData(d); setError(null); } })
        .catch((e: Error) => { if (alive) setError(e.message); })
        .finally(() => { if (alive) setLoading(false); });
    };
    setLoading(true);
    load();
    const t = refreshMs ? window.setInterval(load, refreshMs) : undefined;
    return () => { alive = false; if (t) window.clearInterval(t); };
  }, [path, refreshMs]);
  return { data, error, loading };
}
