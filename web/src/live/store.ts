/**
 * What Dost is doing right now, kept up to date by the program over one connection (/events).
 * Every change arrives as the whole state, so a missed message can never leave this page wrong.
 */
import { useSyncExternalStore } from "react";
import type { Interaction, Sensors, SettingValue, SpeechEvent, State } from "./client";

export type Live = {
  /** starting: never connected yet. lost: the program stopped or the connection broke. */
  link: "starting" | "on" | "lost";
  state: State | null;
  /** Grows with every new conversation entry, so lists know when to load again. */
  entries: number;
  last: Interaction | null;
  settings: Record<string, SettingValue> | null;
};

let live: Live = { link: "starting", state: null, entries: 0, last: null, settings: null };
let speech: { event: SpeechEvent; at: number } | null = null;
const listeners = new Set<() => void>();

function set(change: Partial<Live>) {
  live = { ...live, ...change };
  listeners.forEach((l) => l());
}

export const getLive = () => live;
/** The mouth reads this 60 times a second, so it doesn't go through React. */
export const getSpeech = () => speech;

export function useLive<T>(pick: (l: Live) => T): T {
  return useSyncExternalStore(
    (l) => { listeners.add(l); return () => listeners.delete(l); },
    () => pick(live),
  );
}

export function handle(event: string, data: unknown, now = performance.now()) {
  if (event === "state") {
    const state = data as State;
    if (!state.speech) speech = null;
    set({ state, link: "on" });
  } else if (event === "sensors") {
    if (live.state) set({ state: { ...live.state, sensors: data as Sensors } });
  } else if (event === "speech") {
    const e = data as SpeechEvent | null;          // "at": when the voice is really heard
    speech = e ? { event: e, at: now + (e.heard_in_ms ?? 0) } : null;
  } else if (event === "interaction") {
    set({ entries: live.entries + 1, last: data as Interaction });
  } else if (event === "settings") {
    set({ settings: data as Live["settings"] });
  }
}

export function connect(url = "/events") {
  let source: EventSource | null = null;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let closed = false;

  const open = () => {
    source = new EventSource(url);
    for (const name of ["state", "sensors", "speech", "interaction", "settings"])
      source.addEventListener(name, (e) => handle(name, JSON.parse((e as MessageEvent).data)));
    source.onerror = () => {
      speech = null;
      set({ link: live.state ? "lost" : "starting" });
      // the browser tries again by itself, except after a refusal
      if (source?.readyState === EventSource.CLOSED && !closed) retry = setTimeout(open, 2000);
    };
  };
  open();
  return () => { closed = true; clearTimeout(retry); source?.close(); };
}
