import { type ReactNode, useMemo, useRef } from "react";
import { inDays } from "../features/AboutYou";
import type { Soon, Weather } from "../live/client";
import { useLive } from "../live/store";
import { kindOf, weatherIcon } from "../scene/sky";
import { useTick } from "./hooks";
import { useLiquid } from "./liquid";
import { Icon } from "./parts";

const WET = { rain: "Raining", snow: "Snowing", storm: "Thunderstorm" } as const;
const title = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/**
 * Small stickers above his head for what is going on: the song he is listening to, and
 * otherwise a day coming up and rain or snow outside, taking turns. Pressing one opens what
 * it is about.
 */
export function Stickers({ weather, onOpen }: { weather: Weather | null; onOpen: (pane: "music" | "memory" | "room") => void }) {
  const m = useLive((l) => (l.link === "on" ? l.state?.music : undefined));
  const soon = useLive((l) => (l.link === "on" ? l.state?.soon ?? null : null));
  if (m?.playing && m.track) {
    return (
      <Sticker kind="music" className="now-playing" onClick={() => onOpen("music")}
        label={`Now playing: ${m.track}${m.artist ? ` by ${m.artist}` : ""}. Open Music`}
        art={m.image ? <img className="np-art" src={m.image} alt="" /> : <span className="np-art np-blank"><Icon name="music" /></span>}
        top={m.track} bottom={m.artist} end={<span className="np-bars" aria-hidden="true"><i /><i /><i /></span>} />
    );
  }
  const wet = weather && kindOf(weather.code) in WET ? weather : null;
  return <Turns soon={soon} wet={wet} onOpen={onOpen} />;
}

/** The day coming up and the weather take turns when there are both. */
function Turns({ soon, wet, onOpen }: { soon: Soon | null; wet: Weather | null; onOpen: (pane: "memory" | "room") => void }) {
  const both = !!soon && !!wet;
  const since = useMemo(() => Date.now(), [both]);          // the day comes first, then the weather
  const now = useTick(both, 9000);
  const showSoon = soon && (!wet || Math.floor((now - since) / 9000) % 2 === 0);
  if (showSoon) {
    const day = new Date(`${soon.day}T12:00`);
    const when = soon.days === 0 ? (soon.kind === "birthday" ? "Today. Happy birthday!" : "Today!") : inDays(soon.days);
    return (
      <Sticker kind="soon" onClick={() => onOpen("memory")} label={`${title(soon.label)}: ${when.toLowerCase()}. Open Memory`}
        art={<span className="cal np-art" aria-hidden="true"><b>{day.toLocaleDateString([], { month: "short" })}</b>{day.getDate()}</span>}
        top={title(soon.label)} bottom={when} end={soon.kind === "birthday" ? <span className="np-heart" aria-hidden="true"><Icon name="heart" /></span> : null} />
    );
  }
  if (!wet) return null;
  const kind = kindOf(wet.code) as keyof typeof WET;
  return (
    <Sticker kind={`weather ${kind}`} onClick={() => onOpen("room")}
      label={`${WET[kind]} in ${wet.place || "your town"}, ${Math.round(wet.temp)}°. Open Room`}
      art={<span className="np-art np-weather" aria-hidden="true"><Icon name={weatherIcon(wet)} /></span>}
      top={`${WET[kind]} outside`} bottom={`${wet.place ? `${wet.place} · ` : ""}${Math.round(wet.temp)}°`} end={null} />
  );
}

function Sticker({ kind, className = "", label, art, top, bottom, end, onClick }: {
  kind: string; className?: string; label: string; art: ReactNode; top: string; bottom?: string | null; end: ReactNode; onClick: () => void;
}) {
  const glass = useRef<HTMLButtonElement>(null);
  useLiquid(glass, { bend: 24, blur: 18, rim: 18 });
  return (
    <button ref={glass} type="button" key={kind} data-sticker={kind} className={`sticker glass ${className}`} onClick={onClick} aria-label={label}>
      {art}
      <span className="np-text">
        <span className="np-track">{top}</span>
        {bottom && <span className="np-artist">{bottom}</span>}
      </span>
      {end}
    </button>
  );
}
