import type { Sensor, State } from "../live/client";

export const clock = (ms: number) => new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export function countdown(seconds: number) {
  const s = Math.max(0, Math.ceil(seconds)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  const two = (n: number) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(s % 60)}` : `${m}:${two(s % 60)}`;
}

export function ago(seconds: number) {
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.round(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.round(seconds / 3600)} h ago`;
  return `${Math.round(seconds / 86400)} days ago`;
}

/** The value if it can be trusted. Otherwise null: never show a bad value as a good one. */
export const trusted = (s: Sensor | undefined) => (s?.status === "valid" ? s.value : null);

export function sensorNote(s: Sensor | undefined, what: string): string {
  switch (s?.status) {
    case "valid": return "Live";
    case "invalid": return `The ${what} sensor sends values that can't be right. Check its wires.`;
    case "stale": return `No new value for ${Math.round(s.age_s ?? 0)} s.`;
    case "missing": return `No value from the ${what} sensor yet.`;
    default: return "Dost isn't connected.";
  }
}

/** One plain sentence about how Dost is. */
export function statusLine(state: State | null, link: "starting" | "on" | "lost"): string {
  if (link === "lost") return "The Dost program has stopped";
  if (!state) return "Waking up";
  if (!state.device.connected) return "Not plugged in";
  if (state.activity === "listening") return "Listening";
  if (state.activity === "thinking") return "Thinking";
  if (state.activity === "speaking") return "Talking";
  if (state.asleep) return "Asleep";
  if (state.face === "music") return "Listening to music";
  return state.device.simulator ? "Awake (practice mode, no real Dost)" : "Awake on your desk";
}
