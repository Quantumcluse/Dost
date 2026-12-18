/** Choices about this window that only matter on this computer, kept in the browser. */
import { useSyncExternalStore } from "react";

type Prefs = { solid: boolean };
const KEY = "dost.prefs";
const listeners = new Set<() => void>();
let prefs: Prefs = read();

function read(): Prefs {
  try { return { solid: false, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") }; } catch { return { solid: false }; }
}

export function setPref<K extends keyof Prefs>(key: K, value: Prefs[K]) {
  prefs = { ...prefs, [key]: value };
  try { localStorage.setItem(KEY, JSON.stringify(prefs)); } catch { /* private mode: only for now */ }
  listeners.forEach((l) => l());
}

export const usePrefs = () => useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => prefs);
