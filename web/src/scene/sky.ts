/** What to show outside the window: from the real weather and the clock of this computer. */
import type { Weather } from "../live/client";

export type Part = "night" | "dawn" | "day" | "dusk";
export type Kind = "clear" | "clouds" | "fog" | "rain" | "snow" | "storm";

export function partOfDay(hour: number): Part {
  if (hour < 5.5 || hour >= 19.5) return "night";
  if (hour < 7.5) return "dawn";
  return hour < 17 ? "day" : "dusk";
}

/** WMO weather codes, as Open-Meteo sends them. */
export function kindOf(code: number): Kind {
  if (code <= 1) return "clear";
  if (code <= 3) return "clouds";
  if (code === 45 || code === 48) return "fog";
  if (code >= 95) return "storm";
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return "snow";
  return "rain";
}

export const skyFor = (weather: Weather | null, now: Date) => ({
  part: partOfDay(now.getHours() + now.getMinutes() / 60),
  kind: weather ? kindOf(weather.code) : null,
});

/** The little picture for the weather outside. */
export function weatherIcon(w: Weather): "sun" | "moon" | "cloud" | "fog" | "rain" | "snow" | "storm" {
  const k = kindOf(w.code);
  if (k === "clear") { const h = new Date().getHours(); return h < 6 || h >= 19 ? "moon" : "sun"; }
  return ({ clouds: "cloud", fog: "fog", rain: "rain", snow: "snow", storm: "storm" } as const)[k];
}
