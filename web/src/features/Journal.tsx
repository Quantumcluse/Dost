import { useState } from "react";
import type { Analytics, JournalDay } from "../live/client";
import { useLive } from "../live/store";
import { Bars } from "../ui/Chart";
import { useLoad } from "../ui/hooks";
import { Choice, Problem, Section } from "../ui/parts";
import { FACE_NAMES } from "./Device";

const TYPES: Record<string, string> = { weather: "Weather", math: "Sums", emotion: "Feelings", room_status: "The room", greeting: "Hellos", music: "Music", joke: "Jokes", timer: "Timers", unknown: "Not understood" };
const FACES: Record<string, string> = Object.fromEntries(FACE_NAMES);
const seconds = (ms: number | null) => (ms === null ? "No data" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`);

function title(iso: string) {
  const d = new Date(`${iso}T12:00`), days = Math.round((new Date().setHours(12, 0, 0, 0) - +d) / 86400_000);
  return days === 0 ? "Today" : days === 1 ? "Yesterday" : d.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });
}

export function Journal() {
  const entries = useLive((l) => l.entries);
  const [days, setDays] = useState(7);
  const diary = useLoad<JournalDay[]>("/journal?days=7", entries);
  const { data: a, error } = useLoad<Analytics>(`/analytics?days=${days}`, entries);
  return (
    <>
      <Problem>{diary.error}</Problem>
      <div className="diary">{diary.data?.map((d) => <article key={d.date}><h3>{title(d.date)}</h3><p>{d.lines.join(" ")}</p></article>)}</div>
      <Section title="In numbers" side={<Choice label="Days" value={days} onChange={setDays} options={[[1, "Day"], [7, "Week"], [30, "Month"]]} />}>
        <Problem>{error}</Problem>
        {a && (a.commands ? <>
          <dl className="facts">
            <div><dt>Times you talked</dt><dd>{a.commands}</dd></div>
            <div><dt>By voice</dt><dd>{a.spoken}</dd></div>
            <div><dt>Not understood</dt><dd>{a.not_understood}</dd></div>
            <div><dt>Errors</dt><dd>{a.errors}</dd></div>
            <div><dt>Usual answer time, typed</dt><dd>{seconds(a.typed_ms.median)}</dd></div>
            <div><dt>Usual answer time, spoken</dt><dd>{seconds(a.voice_ms.median)}</dd></div>
          </dl>
          <Bars label="What you talked about" rows={a.commands_by_type.map((c) => ({ name: TYPES[c.name] ?? String(c.name), count: c.count }))} />
          <Bars label="Faces he made" rows={a.faces.map((c) => ({ name: FACES[c.name] ?? String(c.name), count: c.count }))} />
        </> : <p className="quiet">Nobody talked to Dost in this time.</p>)}
        <p><a href="/export/interactions.csv" download>Everything that was said as a table (CSV)</a></p>
      </Section>
    </>
  );
}
