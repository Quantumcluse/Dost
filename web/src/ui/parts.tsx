import type { ReactNode } from "react";

export function Problem({ children }: { children: ReactNode }) {
  return children ? <p className="problem" role="alert">{children}</p> : null;
}

export function Section({ title, children, side }: { title: string; children: ReactNode; side?: ReactNode }) {
  return <section><header><h3>{title}</h3>{side}</header>{children}</section>;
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
  send: "M4 12h15M13 6l6 6-6 6", close: "M6 6l12 12M18 6L6 18", stop: "M7 7h10v10H7z",
  play: "M8 5l11 7-11 7z", pause: "M8 5v14M16 5v14", next: "M6 5l9 7-9 7zM18 5v14", previous: "M18 5l-9 7 9 7zM6 5v14",
};
export function Icon({ name }: { name: keyof typeof ICONS }) {
  return <svg className={`icon icon-${name}`} viewBox="0 0 24 24" aria-hidden="true"><path d={ICONS[name]} /></svg>;
}
