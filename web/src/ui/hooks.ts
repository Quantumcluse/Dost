import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, get } from "../live/client";

const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong.");

/** Loads a path, and again whenever it or `again` changes. Old data stays visible meanwhile. */
export function useLoad<T>(path: string | null, again: unknown = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [count, setCount] = useState(0);
  useEffect(() => {
    if (!path) return;
    const stop = new AbortController();
    get<T>(path, stop.signal).then(
      (d) => { if (!stop.signal.aborted) { setData(d); setError(null); } },
      (e) => { if (!stop.signal.aborted) setError(message(e)); },
    );
    return () => stop.abort();
  }, [path, again, count]);
  return { data, error, setData, reload: useCallback(() => setCount((c) => c + 1), []) };
}

/** Runs something that can fail, one at a time, and keeps the message to show. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const running = useRef(false);
  const run = useCallback(async <T,>(work: () => Promise<T>): Promise<T | undefined> => {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError(null);
    try {
      return await work();
    } catch (e) {
      setError(message(e));
    } finally {
      running.current = false;
      setBusy(false);
    }
  }, []);
  return { busy, error, run, setError };
}

/** The time, renewed often enough for a countdown while `on`. */
export function useTick(on: boolean, ms = 500) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!on) return;
    setNow(Date.now());
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [on, ms]);
  return now;
}
