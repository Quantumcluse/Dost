import { type CSSProperties, memo, useEffect, useState } from "react";
import type { Weather } from "../live/client";
import { useLive } from "../live/store";
import { countdown } from "../ui/format";
import { useTick } from "../ui/hooks";
import { type Kind, type Part, skyFor } from "./sky";

export type Sky = { part: Part; kind: Kind | null; light: "day" | "lamp" | "dark"; tone: "light" | "deep"; sun: { x: number; y: number; moon: boolean } };

/** Where the sun (or the moon) is: x from -1 (east, left) to 1, y from 0 (horizon) to 1 (high). */
export function sunAt(now: Date) {
  const h = now.getHours() + now.getMinutes() / 60;
  const day = h >= 6 && h < 19.5, p = day ? (h - 6) / 13.5 : ((h + 24 - 19.5) % 24) / 10.5;
  return { x: (p - 0.5) * 2, y: Math.max(0, Math.sin(p * Math.PI)), moon: !day };
}

/**
 * The light in his world: the hour and the real weather outside, and his light sensor inside.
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
  const sun = sunAt(now);
  return { ...sky, light, tone: light === "dark" || sky.part === "night" || sky.part === "dusk" ? "deep" : "light", sun: dark ? { ...sun, moon: true } : sun };
}

/** A few stars, the same every time. */
const STARS = Array.from({ length: 56 }, (_, i) => ({ x: (i * 73.7) % 100, y: (i * 41.3) % 58, s: 1 + ((i * 7) % 3) * 0.5 }));
/** Two layers of dots: one stays, one twinkles. Two animated things instead of one per star. */
const starLayer = (odd: boolean) => STARS.filter((_, i) => i % 2 === Number(odd))
  .map((s) => `radial-gradient(${s.s}px ${s.s}px at ${s.x.toFixed(1)}% ${s.y.toFixed(1)}%, #fff 99%, transparent)`).join(",");
const STAR_LAYERS = [starLayer(false), starLayer(true)];
const MOTES = Array.from({ length: 9 }, (_, i) => ({ x: 18 + ((i * 37) % 64), d: (i * 2.3) % 14, t: 16 + ((i * 5) % 9) }));

export const World = memo(function World({ sky, cover }: { sky: Sky; cover: string | null }) {
  const playing = useLive((l) => l.link === "on" && !!l.state?.music.playing);   // specks of light dance only with a song: alone they cost the page 60 frames a second
  const night = sky.sun.moon || sky.light === "dark";
  const clear = !sky.kind || sky.kind === "clear";
  return (
    <div className="world" aria-hidden="true" style={{ "--sx": sky.sun.x.toFixed(3), "--sy": sky.sun.y.toFixed(3) } as CSSProperties}>
      <div className="sky" />
      {night && (clear || sky.kind === "clouds") && (
        <div className="stars">{STAR_LAYERS.map((l, i) => <i key={i} style={{ backgroundImage: l }} />)}</div>
      )}
      <div className="sun" data-moon={sky.sun.moon} data-hidden={!!cover || (!clear && sky.kind !== "clouds")} />
      {cover && <div className="album"><img src={cover} alt="" /></div>}
      {cover && <SongArc />}
      {sky.kind && sky.kind !== "clear" && <div className="clouds" data-kind={sky.kind}><i /><i /><i /><i /></div>}
      <div className="floor"><i className="sheen" /></div>
      <div className="horizon" />
      <div className="pool" />
      {sky.kind && ["rain", "storm", "snow"].includes(sky.kind) && <div className="fall" data-kind={sky.kind} />}
      {sky.kind === "fog" && <div className="fog" />}
      {sky.light === "lamp" && <div className="lamp" />}
      <FloorMarks />
      {playing && <div className="motes">{MOTES.map((m, i) => <i key={i} style={{ left: `${m.x}%`, animationDelay: `-${m.d}s`, animationDuration: `${m.t}s` }} />)}</div>}
      <i className="grain" />
    </div>
  );
});

/** What happens on the floor around him: rings while he listens, and the time left of a timer. */
function FloorMarks() {
  const listening = useLive((l) => l.link === "on" && l.state?.activity === "listening");
  const timer = useLive((l) => (l.link === "on" ? l.state?.timer ?? null : null));
  const now = useTick(!!timer, 1000);
  const left = timer ? Math.max(0, timer.ends_at - now / 1000) : 0, part = timer ? left / timer.total_s : 0;
  const RX = 300, RY = 54;
  // a ring on the floor that starts in front of him and runs out as the time does
  const ring = `M0 ${RY}A${RX} ${RY} 0 1 1 0 ${-RY}A${RX} ${RY} 0 1 1 0 ${RY}`;
  return (
    <svg className="floor-marks" viewBox="-340 -80 680 160">
      {listening && [0, 1, 2].map((n) => <ellipse key={n} className="ripple" rx={RX * 0.6} ry={RY * 0.6} style={{ animationDelay: `${n * 0.6}s` }} />)}
      {timer && <>
        <path className="ring-track" d={ring} />
        <path className="ring-left" d={ring} pathLength={1} strokeDasharray={`${part.toFixed(4)} 1`} />
        <text className="ring-time" x="0" y={RY + 26}>{timer.kind === "focus" ? "Focus" : "Timer"} · {countdown(left)}</text>
      </>}
    </svg>
  );
}

/** How far the song has got, as an arc of light around the cover behind him. */
function SongArc() {
  const m = useLive((l) => l.state?.music);
  const now = useTick(!!m?.playing, 1000);
  if (!m || m.progress_ms === null || !m.duration_ms) return null;
  const at = Math.min(m.duration_ms, m.progress_ms + (m.playing && m.at ? Math.max(0, now - m.at * 1000) : 0));
  return (
    <svg className="song-arc" viewBox="-110 -110 220 220">
      <circle className="arc-track" r="104" />
      <circle className="arc-done" r="104" pathLength={1} strokeDasharray={`${(at / m.duration_ms).toFixed(4)} 1`} transform="rotate(-90)" />
    </svg>
  );
}
