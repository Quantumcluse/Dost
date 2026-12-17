import { memo, useEffect, useState } from "react";
import { Dost } from "../avatar/Dost";
import type { Weather } from "../live/client";
import { useLive } from "../live/store";
import { trusted } from "../ui/format";
import { skyFor } from "./sky";

type Props = { weather: Weather | null; onOpen: (panel: "room" | "music" | "journal") => void; onPet: () => void };

/** The room: 1200 x 760, the desk's edge at y = 560. Wall and desk run on past both sides. */
export function Scene({ weather, onOpen, onPet }: Props) {
  const dark = useLive((l) => (l.link === "on" ? l.state?.sensors.dark : null));
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 60_000);
    return () => clearInterval(t);
  }, []);
  const sky = skyFor(weather, now);
  // The light sensor decides. In the evening a bright room can only mean that a lamp is on.
  const light = dark ? "dark" : sky.part === "night" || sky.part === "dusk" ? "lamp" : "day";

  return (
    <svg className="scene" viewBox="0 0 1200 760" data-light={light} role="group" aria-label="Dost's room">
      <defs>
        <radialGradient id="lamplight"><stop offset="0" stopColor="#f6d77a" stopOpacity=".62" /><stop offset=".55" stopColor="#f6d77a" stopOpacity=".2" /><stop offset="1" stopColor="#f6d77a" stopOpacity="0" /></radialGradient>
        <linearGradient id="beam" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#fff7d8" stopOpacity=".75" /><stop offset="1" stopColor="#fff7d8" stopOpacity="0" /></linearGradient>
        <clipPath id="pane"><rect x="212" y="96" width="300" height="330" rx="10" /></clipPath>
      </defs>

      <rect className="wall" x="-2400" y="-1400" width="6000" height="1964" />
      <Outside part={sky.part} kind={sky.kind} />
      {light === "day" && sky.kind !== "rain" && sky.kind !== "storm" && <path className="sunbeam" d="M512 96L1010 560H560L212 426V96Z" fill="url(#beam)" />}

      <Thermometer onOpen={() => onOpen("room")} />

      <rect className="desk-top" x="-2400" y="546" width="6000" height="30" />
      <rect className="desk" x="-2400" y="576" width="6000" height="900" />
      <path className="grain" d="M-2400 628H420M560 628H3600M-2400 700H250M390 700H900M1030 700H3600" />

      <circle className="lamp-pool" cx="345" cy="470" r="430" fill="url(#lamplight)" opacity={light === "lamp" ? 1 : 0} />
      <Lamp on={light === "lamp"} />
      <Journal onOpen={() => onOpen("journal")} />
      <Player onOpen={() => onOpen("music")} />

      <g transform="translate(600 556)"><Dost onPet={onPet} /></g>
    </svg>
  );
}

const Outside = memo(function Outside({ part, kind }: { part: string; kind: string | null }) {
  const cloudy = kind && kind !== "clear";
  return (
    <g className="outside" data-part-of-day={part} data-weather={kind ?? "unknown"}>
      <rect className="frame" x="196" y="80" width="332" height="362" rx="18" />
      <g clipPath="url(#pane)">
        <rect className="sky" x="212" y="96" width="300" height="330" />
        {part === "night" && !cloudy && [[250, 130], [330, 160], [290, 220], [400, 128], [470, 205], [375, 240], [236, 258]].map(([x, y]) => <circle key={x} className="star" cx={x} cy={y} r="2.2" />)}
        {(!cloudy || kind === "clouds") && (part === "night"
          ? <path className="moon" d="M440 138a30 30 0 1 0 24 50a36 36 0 0 1-24-50Z" />
          : <circle className="sun" cx={part === "day" ? 448 : 400} cy={part === "day" ? 162 : 300} r="27" />)}
        <path className="hill-far" d="M200 350C260 290 300 318 344 288C388 262 420 316 530 280V440H200Z" />
        <path className="hill-near" d="M200 392C280 340 340 376 400 356C450 340 480 366 530 348V440H200Z" />
        {cloudy && (
          <g className="clouds">
            {[[212, 150, 1], [360, 190, 0.8], [520, 140, 0.95]].map(([x, y, s]) => (
              <path key={x} transform={`translate(${x} ${y}) scale(${s})`} d="M0 34a20 20 0 0 1 6-39a30 30 0 0 1 56-5a22 22 0 0 1 28 44Z" />
            ))}
          </g>
        )}
        {(kind === "rain" || kind === "storm") && (
          <g className="rain">{Array.from({ length: 26 }, (_, n) => <path key={n} d={`M${216 + ((n * 47) % 300)} ${60 + ((n * 83) % 360)}l-6 22`} />)}</g>
        )}
        {kind === "snow" && (
          <g className="snow">{Array.from({ length: 26 }, (_, n) => <circle key={n} cx={216 + ((n * 47) % 300)} cy={60 + ((n * 83) % 360)} r={2 + (n % 3)} />)}</g>
        )}
        {kind === "fog" && <path className="fog" d="M200 250H530V440H200Z" />}
      </g>
      <path className="bars" d="M362 96V426M212 262H512" />
      <rect className="sill" x="180" y="436" width="364" height="18" rx="6" />
    </g>
  );
});

/** Anything in the room that opens something: a group that works like a button. */
function Thing({ label, onOpen, children, className }: { label: string; onOpen: () => void; children: React.ReactNode; className: string }) {
  return (
    <g className={`thing ${className}`} role="button" tabIndex={0} aria-label={label} onClick={onOpen}
      onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onOpen(); } }}>
      <title>{label}</title>
      {children}
    </g>
  );
}

function Thermometer({ onOpen }: { onOpen: () => void }) {
  const temp = useLive((l) => l.state?.sensors.temp), hum = useLive((l) => l.state?.sensors.hum);
  const on = useLive((l) => l.link === "on");
  const t = on ? trusted(temp) : null, h = on ? trusted(hum) : null;
  const broken = on && (temp?.status === "invalid" || temp?.status === "missing");
  // 0 to 40 degrees along a tube of 120
  const level = t === null ? 0 : Math.max(0, Math.min(1, t / 40)) * 120;
  const label = t === null ? (broken ? "Thermometer: check the sensor" : "Thermometer: no reading") : `Thermometer: ${t.toFixed(1)} degrees`;
  return (
    <Thing className="thermometer" label={label} onOpen={onOpen}>
      <rect className="board" x="806" y="150" width="150" height="206" rx="16" />
      <circle className="nail" cx="881" cy="166" r="4" />
      <rect className="tube" x="828" y="184" width="16" height="132" rx="8" />
      <circle className="tube" cx="836" cy="324" r="14" />
      {t !== null && <><rect className="mercury" x="832" y={318 - level} width="8" height={level + 4} rx="4" /><circle className="mercury" cx="836" cy="324" r="9.5" /></>}
      <path className="ticks" d="M850 198h8M850 228h8M850 258h8M850 288h8" />
      {t !== null
        ? <text className="reading" x="944" y="246" textAnchor="end">{t.toFixed(0)}°</text>
        : <text className="reading" x="944" y="246" textAnchor="end">?</text>}
      {t !== null
        ? <text className="small" x="944" y="274" textAnchor="end">{h === null ? "no humidity" : `${h.toFixed(0)}% humid`}</text>
        : <><text className="small" x="944" y="274" textAnchor="end">{broken ? "Check" : "No"}</text><text className="small" x="944" y="292" textAnchor="end">{broken ? "sensor" : "reading"}</text></>}
    </Thing>
  );
}

function Lamp({ on }: { on: boolean }) {
  return (
    <g className="lamp" data-on={on}>
      <ellipse className="lamp-base" cx="300" cy="548" rx="46" ry="10" />
      <path className="lamp-arm" d="M300 544L272 430L338 352" />
      <circle className="lamp-joint" cx="272" cy="430" r="7" />
      <path className="lamp-bulb" d="M322 372a24 24 0 0 0 42 18Z" />
      <path className="lamp-shade" d="M318 336L350 322L392 372L318 408C306 380 306 356 318 336Z" />
    </g>
  );
}

function Journal({ onOpen }: { onOpen: () => void }) {
  return (
    <Thing className="journal" label="Journal: what happened each day" onOpen={onOpen}>
      <path className="pages" d="M392 552L404 536H508L500 552Z" />
      <path className="cover" d="M386 552H502V560H386Z" />
      <path className="cover" d="M400 530H512L506 538H396Z" />
      <path className="ribbon" d="M478 538V566L472 561L466 566V538Z" />
      <path className="pencil" d="M410 526L476 518" />
    </Thing>
  );
}

function Player({ onOpen }: { onOpen: () => void }) {
  const music = useLive((l) => l.state?.music), on = useLive((l) => l.link === "on");
  const playing = on && !!music?.playing, track = on ? music?.track : null;
  return (
    <Thing className="player" label={track ? `Record player: ${track}${playing ? "" : ", paused"}` : "Record player: no song"} onOpen={onOpen}>
      <path className="player-box" d="M752 520H972V552C972 558 968 562 962 562H762C756 562 752 558 752 552Z" />
      <circle className="knob" cx="774" cy="542" r="6" /><circle className="knob" cx="794" cy="542" r="6" />
      <path className="lid" d="M760 516L772 400H984L972 516Z" />
      <g transform="translate(868 458) skewX(-5)">
        <g className="record" data-playing={playing}>
          <circle className="vinyl" r="49" /><circle className="groove" r="40" /><circle className="groove" r="32" />
          <clipPath id="label"><circle r="22" /></clipPath>
          <circle className="record-label" r="22" />
          {music?.image && on && <image href={music.image} x="-22" y="-22" width="44" height="44" clipPath="url(#label)" preserveAspectRatio="xMidYMid slice" />}
          <circle className="hole" r="3" />
        </g>
      </g>
      <path className="needle" data-playing={playing} d="M946 418L934 470L908 486" />
    </Thing>
  );
}
