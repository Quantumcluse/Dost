import { useId, useRef, useState } from "react";

type Props = {
  title: string; unit: string; start: number; step: number; values: (number | null)[];
  digits?: number; floor?: number;
  /** Smallest height of the scale, so that noise doesn't look like drama. */
  span: number;
};

const W = 400, H = 120, LEFT = 40, BOTTOM = 20, TOP = 8;

/** The stretches between gaps. */
export function runs(values: (number | null)[]): [number, number][][] {
  const out: [number, number][][] = [];
  let run: [number, number][] = [];
  values.forEach((v, i) => {
    if (v === null) { if (run.length) out.push(run); run = []; } else run.push([i, v]);
  });
  if (run.length) out.push(run);
  return out;
}

/** One value over time. Where there was no valid reading the line stops: nothing is made up. */
export function Chart({ title, unit, start, step, values, digits = 0, span, floor }: Props) {
  const [at, setAt] = useState<number | null>(null);
  const box = useRef<SVGSVGElement>(null);
  const id = useId();
  const known = values.filter((v): v is number => v !== null);
  if (!known.length) return (
    <figure className="chart"><figcaption><span>{title}</span></figcaption><p className="quiet">No valid readings in this time.</p></figure>
  );
  let low = Math.min(...known), high = Math.max(...known);
  const missing = span - (high - low);
  if (missing > 0) { low -= missing / 2; high += missing / 2; }
  if (floor !== undefined && low < floor) { high += floor - low; low = floor; }
  const n = values.length - 1;
  const x = (i: number) => LEFT + (i / n) * (W - LEFT - 6);
  const y = (v: number) => TOP + (1 - (v - low) / (high - low)) * (H - TOP - BOTTOM);
  const when = (i: number) => new Date((start + i * step) * 1000);
  const long = n * step > 86400 * 1.5;
  const name = (d: Date) => long ? d.toLocaleDateString([], { weekday: "short", day: "numeric" }) : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const show = (v: number) => `${v.toFixed(digits)}${unit}`;
  const range = `${show(Math.min(...known))} to ${show(Math.max(...known))}`;
  const move = (e: React.PointerEvent) => {
    const b = box.current!.getBoundingClientRect();
    const i = Math.round(((((e.clientX - b.x) / b.width) * W - LEFT) / (W - LEFT - 6)) * n);
    setAt(Math.max(0, Math.min(n, i)));
  };
  const picked = at === null ? null : values[at];
  return (
    <figure className="chart">
      <figcaption>
        <span>{title}</span>
        <output aria-live="off">{at === null ? range
          : `${when(at).toLocaleString([], { weekday: long ? "short" : undefined, hour: "2-digit", minute: "2-digit" })}: ${picked === null ? "no reading" : show(picked)}`}</output>
      </figcaption>
      <svg ref={box} viewBox={`0 0 ${W} ${H}`} role="img" tabIndex={0} aria-labelledby={id}
        onPointerMove={move} onPointerLeave={() => setAt(null)} onBlur={() => setAt(null)}
        onKeyDown={(e) => {
          const d = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
          if (d) { e.preventDefault(); setAt((a) => Math.max(0, Math.min(n, (a ?? n) + d))); }
        }}>
        <title id={id}>{`${title}: ${range}. The arrow keys read single values.`}</title>
        {[low, (low + high) / 2, high].map((v) => (
          <g key={v}><path className="grid" d={`M${LEFT} ${y(v)}H${W - 6}`} /><text x={LEFT - 6} y={y(v) + 4} textAnchor="end">{v.toFixed(high - low < 5 ? 1 : 0)}</text></g>
        ))}
        {[0, 0.5, 1].map((p) => (
          <text key={p} x={x(p * n)} y={H - 4} textAnchor={p === 0 ? "start" : p === 1 ? "end" : "middle"}>{p === 1 ? "now" : name(when(Math.round(p * n)))}</text>
        ))}
        {runs(values).map((run) => run.length === 1
          ? <circle key={run[0][0]} className="point" cx={x(run[0][0])} cy={y(run[0][1])} r="2.5" />
          : <path key={run[0][0]} className="series" d={"M" + run.map(([i, v]) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("L")} />)}
        {at !== null && <path className="cross" d={`M${x(at)} ${TOP}V${H - BOTTOM}`} />}
        {at !== null && picked !== null && <circle className="pick" cx={x(at)} cy={y(picked)} r="4.5" />}
      </svg>
    </figure>
  );
}

/** Counts side by side. Every bar has its number, so the bars only help the eye. */
export function Bars({ rows, label }: { rows: { name: string; count: number }[]; label: string }) {
  const most = Math.max(1, ...rows.map((r) => r.count));
  return (
    <table className="bars-table">
      <caption>{label}</caption>
      <tbody>{rows.map((r) => (
        <tr key={r.name}><th scope="row">{r.name}</th><td className="bar-cell"><i style={{ width: `${(r.count / most) * 100}%` }} /></td><td>{r.count}</td></tr>
      ))}</tbody>
    </table>
  );
}
