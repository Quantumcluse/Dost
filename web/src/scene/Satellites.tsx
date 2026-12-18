import type { CSSProperties, ReactNode } from "react";
import { attend } from "../avatar/attention";
import { del, type Interaction, type Weather } from "../live/client";
import { useLive } from "../live/store";
import { countdown, trusted } from "../ui/format";
import { useLoad, useTick } from "../ui/hooks";
import type { LensId } from "../ui/Lens";
import { Icon, type IconName } from "../ui/parts";
import { kindOf } from "./sky";

type Props = { open: LensId | null; onOpen: (id: LensId | null) => void; weather: Weather | null };

/** Where each one sits on the ring around him, in degrees: 0 is to his right, 90 in front of his feet. */
const ANGLE: Record<string, number> = { music: -28, memory: 24, time: 154, room: 208 };

/**
 * His satellites: small glass worlds on a ring around Dost, each with one live fact. Pressing one
 * makes it grow into its lens; while a lens is open they step back. The ring passes behind his head
 * and in front of his body.
 */
export function Satellites({ open, onOpen, weather }: Props) {
  const p = { open, onOpen };
  return (
    <>
      <div className="ring back" aria-hidden="true" />
      <div className="orbit">
        <RoomSat {...p} weather={weather} />
        <TimeSat {...p} />
        <MusicSat {...p} />
        <MemorySat {...p} />
      </div>
      <div className="ring front" aria-hidden="true" />
    </>
  );
}

function Sat({ id, open, onOpen, label, children, caption, className }: {
  id: LensId; open: LensId | null; onOpen: Props["onOpen"]; label: string; children: ReactNode; caption: ReactNode; className?: string;
}) {
  const a = ANGLE[id];
  // he glances at the one under the pointer
  const look = () => attend("hover", { x: Math.cos((a * Math.PI) / 180) * 0.9, y: Math.sin((a * Math.PI) / 180) * 0.6 - 0.1 });
  return (
    <button className={`sat ${Math.cos((a * Math.PI) / 180) < 0 ? "west" : "east"} ${className ?? ""}`} data-sat={id} data-opens={id} aria-expanded={open === id} aria-label={label}
      onClick={() => onOpen(open === id ? null : id)} onPointerEnter={look} onPointerLeave={() => attend("hover", null)}
      onFocus={look} onBlur={() => attend("hover", null)}
      style={{ "--a": `${a}deg`, viewTransitionName: open === id ? undefined : `lens-${id}` } as CSSProperties}>
      <span className="orb glass">{children}</span>
      <span className="caption">{caption}</span>
    </button>
  );
}

function RoomSat(p: Omit<Props, "weather"> & { weather: Weather | null }) {
  const sensors = useLive((l) => (l.link === "on" ? l.state?.sensors : null));
  const t = trusted(sensors?.temp), h = trusted(sensors?.hum), light = trusted(sensors?.light);
  const broken = [sensors?.temp, sensors?.hum].some((s) => s?.status === "invalid" || s?.status === "missing");
  const bits = [h !== null && `${h.toFixed(0)}%`, light !== null && (sensors?.dark ? "dark" : "bright")].filter(Boolean).join(" · ");
  const w = p.weather;
  return (
    <Sat id="room" {...p} className="big"
      label={`Room: ${t !== null ? `${t.toFixed(1)} degrees` : broken ? "check sensor" : "no reading"}${bits ? `, ${bits}` : ""}${w ? `, ${w.temp.toFixed(0)} degrees outside` : ""}`}
      caption={<><b>Room</b>{bits && <span>{bits}</span>}</>}>
      {t !== null ? <span className="orb-number">{t.toFixed(1)}<i>°</i></span>
        : <span className="orb-words" data-bad={broken}>{broken ? "Check sensor" : "No reading"}</span>}
      {w && <span className="moon glass" title={`${w.temp.toFixed(0)}° and ${w.desc.toLowerCase()} outside`}><Icon name={weatherIcon(w)} /><span>{w.temp.toFixed(0)}°</span></span>}
    </Sat>
  );
}

export function weatherIcon(w: Weather): IconName {
  const k = kindOf(w.code);
  if (k === "clear") { const h = new Date().getHours(); return h < 6 || h >= 19 ? "moon" : "sun"; }
  return ({ clouds: "cloud", fog: "fog", rain: "rain", snow: "snow", storm: "storm" } as const)[k];
}

const R = 46, ROUND = 2 * Math.PI * R;

function TimeSat(p: Omit<Props, "weather">) {
  const timer = useLive((l) => (l.link === "on" ? l.state?.timer : null));
  const now = useTick(!!timer, 250);
  if (!timer) return <Sat id="time" {...p} label="Timer and focus" caption={<><b>Timer</b><span>or focus</span></>}><Icon name="time" /></Sat>;
  const left = timer.ends_at - now / 1000, done = Math.max(0, Math.min(1, 1 - left / timer.total_s));
  const kind = timer.kind === "focus" ? "Focus" : "Timer";
  return (
    <>
      <Sat id="time" {...p} className="running" label={`${kind}: ${countdown(left)} left`} caption={<><b>{kind}</b><span>until {new Date(timer.ends_at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span></>}>
        <svg className="orb-ring" viewBox="-50 -50 100 100" aria-hidden="true"><circle r={R} strokeDasharray={`${done * ROUND} ${ROUND}`} transform="rotate(-90)" /></svg>
        <span className="orb-count" role="timer">{countdown(left)}</span>
      </Sat>
      <button className="round sat-stop glass" aria-label="Stop the timer" style={{ "--a": `${ANGLE.time}deg` } as CSSProperties}
        onClick={() => { del("/timer").catch(() => {}); }}><Icon name="close" /></button>
    </>
  );
}


function MusicSat(p: Omit<Props, "weather">) {
  const m = useLive((l) => (l.link === "on" ? l.state?.music : null));
  const playing = !!m?.playing;
  return (
    <Sat id="music" {...p} className={`big disc ${playing ? "playing" : ""}`}
      label={m?.track ? `Music: ${m.track}${m.artist ? ` by ${m.artist}` : ""}${playing ? "" : ", paused"}` : "Music"}
      caption={m?.track ? <><b>{m.track}</b>{m.artist && <span>{m.artist}</span>}</> : <><b>Music</b><span>{m?.connected ? "nothing playing" : "connect Spotify"}</span></>}>
      {m?.image ? <img src={m.image} alt="" /> : <Icon name="music" />}
    </Sat>
  );
}

function MemorySat(p: Omit<Props, "weather">) {
  const entries = useLive((l) => l.entries), on = useLive((l) => l.link === "on");
  const recent = useLoad<Interaction[]>(on ? "/interactions?limit=200" : null, entries).data;
  const day = new Date().toDateString();
  const n = (recent ?? []).filter((e) => e.source !== "idle" && new Date(e.ts).toDateString() === day).length;
  return (
    <Sat id="memory" {...p} label={`Memory: ${n} ${n === 1 ? "talk" : "talks"} today`}
      caption={<><b>Memory</b><span>{n === 1 ? "talk" : "talks"} today</span></>}>
      <span className="orb-number small">{n}</span>
    </Sat>
  );
}
