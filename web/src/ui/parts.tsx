import type { ReactNode } from "react";

export function Problem({ children }: { children: ReactNode }) {
  return children ? <p className="problem" role="alert">{children}</p> : null;
}

/** A group inside a lens: a lighter layer of glass with a heading. */
export function Section({ title, children, side, className }: { title: string; children: ReactNode; side?: ReactNode; className?: string }) {
  return <section className={className}><header><h3>{title}</h3>{side}</header>{children}</section>;
}

export function Choice<T extends string | number>({ label, value, options, onChange }: {
  label: string; value: T; options: [T, string][]; onChange: (v: T) => void;
}) {
  return (
    <div className="choice" role="radiogroup" aria-label={label}>
      {options.map(([v, name]) => (
        <label key={v}><input type="radio" name={label} checked={v === value} onChange={() => onChange(v)} /><span>{name}</span></label>
      ))}
    </div>
  );
}

const ICONS = {
  mic: "M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3ZM5 11a7 7 0 0 0 14 0M12 18v3",
  send: "M5 12h14M13 6l6 6-6 6", close: "M6 6l12 12M18 6L6 18", stop: "M7 7h10v10H7z",
  play: "M8 5l11 7-11 7z", pause: "M8 5v14M16 5v14", next: "M6 5l9 7-9 7zM18 5v14", previous: "M18 5l-9 7 9 7zM6 5v14",
  room: "M14 14.8V5a2 2 0 0 0-4 0v9.8a4 4 0 1 0 4 0ZM12 17.5v-6",
  music: "M9 18V6l11-2v12M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  time: "M12 21a8 8 0 1 0 0-16 8 8 0 0 0 0 16ZM12 9v4l2.5 2M10 2h4",
  memory: "M4 19V6a2 2 0 0 1 2-2h12v13H6a2 2 0 0 0-2 2Zm0 0a2 2 0 0 0 2 2h12M9 8h5M9 11h3",
  device: "M7 4h10a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3V7a3 3 0 0 1 3-3ZM9 9v2M15 9v2M8 20h8M12 16v4",
  settings: "M4 7h10M18 7h2M4 17h4M12 17h8M16 5v4M10 15v4",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6v.6M12 17h.01",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM20 20l-4-4",
  drop: "M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11Z",
  light: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3Z",
  sun: "M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10ZM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4",
  moon: "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z",
  cloud: "M7 18h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 11a3.5 3.5 0 0 0 1 7Z",
  rain: "M7 15h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 8a3.5 3.5 0 0 0 1 7ZM8 18l-1 3M12 18l-1 3M16 18l-1 3",
  snow: "M7 14h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 7a3.5 3.5 0 0 0 1 7ZM8 18h.01M12 20h.01M16 18h.01M10 22h.01M14 22h.01",
  fog: "M4 9h16M6 13h12M4 17h16",
  storm: "M7 14h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 7a3.5 3.5 0 0 0 1 7ZM13 14l-3 4h4l-3 4",
  heart: "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10Z",
  sleep: "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5Z",
  undo: "M4 9h11a5 5 0 0 1 0 10H8M8 5L4 9l4 4",
  plus: "M12 5v14M5 12h14",
  game: "M7 8h10a5 5 0 0 1 4.6 7l-.4 1a2.6 2.6 0 0 1-4.4.6L15 15H9l-1.8 1.6a2.6 2.6 0 0 1-4.4-.6l-.4-1A5 5 0 0 1 7 8ZM8 10.5v3M6.5 12h3M15.5 11h.01M17.5 13h.01",
  download: "M12 4v11M7 10l5 5 5-5M5 20h14",
};
export type IconName = keyof typeof ICONS;
const FILLED = new Set(["stop", "play", "next", "previous"]);

export function Icon({ name }: { name: IconName }) {
  return <svg className="icon" data-filled={FILLED.has(name)} viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[name]} /></svg>;
}
