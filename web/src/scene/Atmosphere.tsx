import { memo, useEffect, useState } from "react";
import type { Weather } from "../live/client";
import { useLive } from "../live/store";
import { type Kind, type Part, skyFor } from "./sky";

export type Sky = { part: Part; kind: Kind | null; light: "day" | "lamp" | "dark"; tone: "light" | "deep" };

/**
 * The light around Dost: the hour and the real weather outside, and his light sensor inside.
 * When the sensor says your room is dark, it's night in here too. In the evening a bright room can
 * only mean that a lamp is on, so a warm lamp glows.
 */
export function useSky(weather: Weather | null): Sky {
  const dark = useLive((l) => (l.link === "on" ? l.state?.sensors.dark : null));
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(t);
  }, []);
  const sky = skyFor(weather, now);
  const light = dark ? "dark" : sky.part === "night" || sky.part === "dusk" ? "lamp" : "day";
  return { ...sky, light, tone: light === "dark" || sky.part === "night" || sky.part === "dusk" ? "deep" : "light" };
}

export const Atmosphere = memo(function Atmosphere({ kind, part }: { kind: Kind | null; part: Part }) {
  return (
    <div className="atmosphere" aria-hidden="true">
      <i className="glow-a" /><i className="glow-b" /><i className="glow-c" />
      <i className="lamp" />
      {part === "night" && (!kind || kind === "clear" || kind === "clouds") && <i className="stars" />}
      {kind && kind !== "clear" && <i className="weather" data-kind={kind} />}
      <i className="grain" />
    </div>
  );
});
