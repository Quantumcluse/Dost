/** Requests to the Dost program. Errors carry a sentence that can be shown as it is. */
import type { components } from "./api";

type S = components["schemas"];
export type State = S["State"];
export type Face = State["face"];
export type Sensors = S["Sensors"];
export type Sensor = S["Sensor"];
export type Interaction = S["Interaction"];
export type Result = S["Result"];
export type Series = S["Series"];
export type Analytics = S["Analytics"];
export type JournalDay = S["JournalDay"];
export type Weather = S["Weather"];
export type Track = S["Track"];
export type LogLine = S["LogLine"];
export type VoiceInfo = S["VoiceInfo"];
export type AboutYou = S["AboutYou"];
export type Focus = S["Focus"];
export type Soon = S["Soon"];
export type SaathiSettings = S["SaathiSettings"];
export type Mode = State["mode"];
export type SettingValue = string | number | boolean | null;
export type SettingsReply = { values: Record<string, SettingValue>; defaults: Record<string, SettingValue> };
export type SpotifyAccount = {
  client_id: string | null; redirect_uri: string; configured: boolean; connected: boolean;
  account: string | null; product: string | null;
};
/** Sent once when he starts speaking: how open the mouth is, step by step. */
export type SpeechEvent = { text: string; duration_ms: number; started_at: number; loudness: number[]; step_ms: number; heard_in_ms?: number };

export class ApiError extends Error {}

async function ask<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path, {
      method, signal,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError("The Dost program isn't answering. Is it still running?");
  }
  const data = await r.json().catch(() => null);
  if (!r.ok) {
    const d = data?.detail;
    throw new ApiError(typeof d === "string" ? sentence(d) : d?.[0]?.msg ? sentence(d[0].msg) : `That didn't work (${r.status}).`);
  }
  return data as T;
}

const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1) + (/[.!?]$/.test(s) ? "" : ".");

export const get = <T>(path: string, signal?: AbortSignal) => ask<T>("GET", path, undefined, signal);
export const post = <T>(path: string, body?: unknown) => ask<T>("POST", path, body);
export const patch = <T>(path: string, body: unknown) => ask<T>("PATCH", path, body);
export const put = <T>(path: string, body: unknown) => ask<T>("PUT", path, body);
export const del = <T>(path: string) => ask<T>("DELETE", path);

export const say = (text: string) => post<Result>("/infer/text", { text, source: "dashboard" });
export const music = (body: { action: "play" | "pause" | "resume" | "next" | "previous"; song?: string; uri?: string }) =>
  post<Result>("/spotify/play", { ...body, source: "dashboard" });
