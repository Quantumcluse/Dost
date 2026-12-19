import type { Page } from "@playwright/test";
import type { State } from "../src/live/client";

const now = () => Date.now() / 1000;
const ok = (value: number) => ({ value, status: "valid" as const, age_s: 0.4 });

export const calm: State = {
  connected: true, reading: null, face: "neutral", text: "", led: [0, 0, 0], servo: null, buzz: "none", rule: "rest_awake", reason: "",
  asleep: false, joke_waiting: false, music_playing: false, music_track: null, activity: "idle", layer: "rest", listen_until: null, speech: null,
  music: { playing: false, track: null, artist: null, image: null, device: null, uri: null, progress_ms: null, duration_ms: null, at: null, connected: false, configured: false, account: null },
  timer: null, device: { connected: true, simulator: false, port: "COM3", firmware: "3.0.0", proto: 2, last_ack_ms: 31, last_touch: null },
  sensors: { temp: ok(24.3), hum: ok(45), light: ok(860), dark: false }, problems: [], voice_on: true, soon: null, outside: null, game: null, beat: null, mode: "dost", mood: "calm",
};

export const playing: Partial<State> = {
  face: "music", text: "Blinding Lights", music_playing: true, music_track: "Blinding Lights", layer: "music", led: [30, 90, 160],
  music: { ...calm.music, playing: true, track: "Blinding Lights", artist: "The Weeknd", device: "Laptop", progress_ms: 61_000, duration_ms: 200_000, at: now(), connected: true, configured: true },
};

/** Opens the page with a live connection that the test controls. */
export async function openWith(page: Page, state: Partial<State>, hash = "") {
  await page.addInitScript(() => {
    class FakeSource extends EventTarget {
      static CLOSED = 2; readyState = 1; onerror: (() => void) | null = null;
      constructor() { super(); (window as any).source = this; }
      close() {}
    }
    (window as any).EventSource = FakeSource;
  });
  await page.goto(`/${hash}`);
  await page.waitForFunction(() => (window as any).source);
  await show(page, state);
}

export const send = (page: Page, event: string, data: unknown) =>
  page.evaluate(([e, d]) => { (window as any).source.dispatchEvent(new MessageEvent(e as string, { data: JSON.stringify(d) })); }, [event, data] as const);
export const show = (page: Page, state: Partial<State>) => send(page, "state", { ...calm, ...state });
export const lose = (page: Page) => page.evaluate(() => { (window as any).source.onerror(); });
