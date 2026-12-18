import { type FormEvent, useState } from "react";
import { type AboutYou as Known, del, post, type Soon } from "../live/client";
import { useLive } from "../live/store";
import { useLoad } from "../ui/hooks";
import { Icon, Problem, Section } from "../ui/parts";

const long = (iso: string) => new Date(`${iso}T12:00`).toLocaleDateString([], { weekday: "short", day: "numeric", month: "long" });
export const inDays = (n: number) => (n === 0 ? "Today" : n === 1 ? "Tomorrow" : `In ${n} days`);
const title = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** What you told him about you, and the days you count down to. Only on this laptop. */
export function AboutYou() {
  const entries = useLive((l) => l.entries);
  const { data, error, setData } = useLoad<Known>("/memory", entries);
  const [problem, setProblem] = useState<string | null>(null);
  const run = (p: Promise<Known>) => p.then((d) => { setData(d); setProblem(null); }, (e: Error) => setProblem(e.message));
  if (!data) return <Problem>{error}</Problem>;
  const empty = !data.facts.length && !data.likes.length && !data.dates.length;
  return (
    <>
      <p className="says">{empty
        ? "Tell me about you and I'll remember. Say \"my name is…\", \"my favourite song is…\" or \"my exam is on 25 December\"."
        : "This is what you told me. It stays on this laptop, and you can take anything back."}</p>
      <Problem>{problem ?? error}</Problem>
      {(data.facts.length > 0 || data.likes.length > 0) && (
        <Section title="What I know">
          <dl className="facts">
            {data.facts.map((f) => (
              <div key={f.key}>
                <dt>{f.label}</dt><dd>{f.value}</dd>
                <button type="button" className="round small" aria-label={`Forget: ${f.label.toLowerCase()}`} onClick={() => run(del(`/memory/facts/${encodeURIComponent(f.key)}`))}><Icon name="close" /></button>
              </div>
            ))}
          </dl>
          {data.likes.length > 0 && (
            <div className="likes" role="group" aria-label="What you like">
              <span className="label">You like</span>
              {data.likes.map((l) => (
                <span className="chip" key={l}>{l}
                  <button type="button" aria-label={`Forget that you like ${l}`} onClick={() => run(del(`/memory/facts/${encodeURIComponent(`like:${l}`)}`))}><Icon name="close" /></button>
                </span>
              ))}
            </div>
          )}
        </Section>
      )}
      <Section title="Counting down">
        {data.dates.length > 0 && <ol className="dates">{data.dates.map((d) => <DateRow key={`${d.kind}${d.id}`} d={d} onForget={() => run(del(d.kind === "birthday" ? "/memory/facts/birthday" : `/memory/dates/${d.id}`))} />)}</ol>}
        <AddDate onAdd={(label, day, yearly) => run(post("/memory/dates", { label, day, yearly }))} />
      </Section>
      {!empty && <button type="button" className="pill small" onClick={() => { if (confirm("Forget everything you told Dost about you?")) run(del("/memory")); }}>Forget everything</button>}
    </>
  );
}

function DateRow({ d, onForget }: { d: Soon; onForget: () => void }) {
  const day = new Date(`${d.day}T12:00`);
  return (
    <li>
      <span className="cal" aria-hidden="true"><b>{day.toLocaleDateString([], { month: "short" })}</b>{day.getDate()}</span>
      <span className="date-text"><span className="date-name">{title(d.label)}</span><span className="quiet">{inDays(d.days)} · {long(d.day)}{d.yearly && d.kind !== "birthday" ? " · every year" : ""}</span></span>
      <button type="button" className="round small" aria-label={`Forget ${d.label.toLowerCase()}`} onClick={onForget}><Icon name="close" /></button>
    </li>
  );
}

function AddDate({ onAdd }: { onAdd: (label: string, day: string, yearly: boolean) => void }) {
  const [label, setLabel] = useState(""), [day, setDay] = useState(""), [yearly, setYearly] = useState(false);
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!label.trim() || !day) return;
    onAdd(label.trim(), day, yearly);
    setLabel(""); setDay(""); setYearly(false);
  };
  return (
    <form className="add-date" onSubmit={submit}>
      <label className="field"><span>What</span><input value={label} maxLength={60} placeholder="Maths exam" onChange={(e) => setLabel(e.target.value)} /></label>
      <label className="field"><span>When</span><input type="date" value={day} min={yearly ? undefined : today} onChange={(e) => setDay(e.target.value)} /></label>
      <label className="check"><input type="checkbox" checked={yearly} onChange={(e) => setYearly(e.target.checked)} /> Every year</label>
      <button type="submit" className="pill small" disabled={!label.trim() || !day}><Icon name="plus" />Count down</button>
    </form>
  );
}
