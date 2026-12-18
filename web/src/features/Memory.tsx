import { useState } from "react";
import type { Analytics, Interaction, JournalDay } from "../live/client";
import { useLive } from "../live/store";
import { Bars } from "../ui/Chart";
import { useLoad } from "../ui/hooks";
import { Choice, Icon, Problem, Section } from "../ui/parts";
import { AboutYou } from "./AboutYou";
import { FACE_NAMES } from "./Device";

const TYPES: Record<string, string> = { weather: "Weather", math: "Sums", emotion: "Feelings", room_status: "The room", greeting: "Hellos", music: "Music", joke: "Jokes", timer: "Timers", memory: "About you", unknown: "Not understood" };
const FACES: Record<string, string> = Object.fromEntries(FACE_NAMES);
const seconds = (ms: number | null) => (ms === null ? "No data" : ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`);
const IDEAS = ["What's the weather?", "How is the room?", "Tell me a joke", "I'm happy today"];

/** Things he did without being asked. */
const OWN: Record<string, string> = {
  light_asleep: "It got dark, so I went to sleep.", light_awake: "It got bright, so I woke up.",
  idle_asleep: "It was quiet and dark, so I went to sleep.", manual_asleep: "I was sent to bed.",
  timer_done: "The timer went off.", focus_done: "A focus session ended.", welcome_back: "I said welcome back.",
  happy_birthday: "I wished you a happy birthday.", countdown_today: "I reminded you that today's the day.",
  countdown_tomorrow: "I reminded you that tomorrow's the day.",
};

function dayTitle(d: Date) {
  const days = Math.round((new Date().setHours(12, 0, 0, 0) - new Date(d).setHours(12, 0, 0, 0)) / 86400_000);
  return days === 0 ? "Today" : days === 1 ? "Yesterday" : d.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });
}

type View = "diary" | "said" | "numbers" | "you";
let next: View | null = null;
/** The next time Memory opens, it opens on About you (from a date's sticker). */
export const showAboutYouNext = () => { next = "you"; };

/** What happened: his diary, every conversation, and the numbers. */
export function Memory({ onSay }: { onSay: (text: string) => void }) {
  const [view, setView] = useState<View>(() => { const v = next ?? "diary"; next = null; return v; });
  return (
    <>
      <Choice label="Show" value={view} onChange={setView} options={[["diary", "Diary"], ["said", "Talks"], ["numbers", "Numbers"], ["you", "About you"]]} />
      {view === "diary" && <Diary />}
      {view === "said" && <Said onSay={onSay} />}
      {view === "numbers" && <Numbers />}
      {view === "you" && <AboutYou />}
    </>
  );
}

function Diary() {
  const entries = useLive((l) => l.entries);
  const diary = useLoad<JournalDay[]>("/journal?days=7", entries);
  const recent = useLoad<Interaction[]>("/interactions?limit=200", entries).data;
  const today = (recent ?? []).filter((e) => new Date(e.ts).toDateString() === new Date().toDateString());
  return (
    <>
      <Ribbon moments={today} />
      <Problem>{diary.error}</Problem>
      <div className="diary">{diary.data?.map((d) => (
        <article key={d.date}><h3>{dayTitle(new Date(`${d.date}T12:00`))}</h3><p>{d.lines.join(" ")}</p></article>
      ))}</div>
      {diary.data && !diary.data.length && <p className="quiet">Nothing has happened yet that he could write down.</p>}
    </>
  );
}

/** Today from midnight to midnight, with a mark for each moment. */
function Ribbon({ moments }: { moments: Interaction[] }) {
  const [shown, setShown] = useState<Interaction | null>(null);
  const hour = (e: Interaction) => { const d = new Date(e.ts); return d.getHours() + d.getMinutes() / 60; };
  const now = new Date(), nowH = now.getHours() + now.getMinutes() / 60;
  return (
    <figure className="ribbon">
      <figcaption><span>Today, hour by hour</span><span>{moments.length} {moments.length === 1 ? "moment" : "moments"}</span></figcaption>
      <div className="ribbon-line">
        <i className="ribbon-past" style={{ width: `${(nowH / 24) * 100}%` }} />
        {moments.map((e) => (
          <button key={e.id} className="moment" data-own={e.source === "idle"} style={{ left: `${(hour(e) / 24) * 100}%` }}
            aria-label={`${new Date(e.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}: ${e.heard || OWN[e.rule ?? ""] || e.answer || "a moment"}`}
            onPointerEnter={() => setShown(e)} onFocus={() => setShown(e)} onPointerLeave={() => setShown(null)} onBlur={() => setShown(null)} />
        ))}
      </div>
      <p className="ribbon-hours" aria-hidden="true"><span>0:00</span><span>6:00</span><span>12:00</span><span>18:00</span><span>24:00</span></p>
      <p className="ribbon-shown" aria-live="polite">{shown ? <><time>{new Date(shown.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time> {shown.source === "idle" ? OWN[shown.rule ?? ""] ?? shown.answer : <>“{shown.heard}” <span className="quiet">→ {shown.answer || shown.error}</span></>}</> : " "}</p>
    </figure>
  );
}

export function Entry({ e }: { e: Interaction }) {
  const time = <time>{new Date(e.ts).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</time>;
  if (e.source === "idle")
    return <li className="entry own"><p>{OWN[e.rule ?? ""] ?? e.answer ?? "I did something on my own."}</p>{time}</li>;
  return (
    <li className="entry">
      <p className="you">{e.heard || <em>Nothing heard</em>}</p>
      <p className="dost-says">{e.error ? `That went wrong: ${e.error}` : e.answer || `Made a ${e.face ?? "neutral"} face`}</p>
      {time}
    </li>
  );
}

function Said({ onSay }: { onSay: (text: string) => void }) {
  const entries = useLive((l) => l.entries);
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(40);
  const q = search.trim() ? `&search=${encodeURIComponent(search.trim())}` : "";
  const { data, error } = useLoad<Interaction[]>(`/interactions?limit=${limit}${q}`, entries);
  return (
    <>
      <label className="field search"><Icon name="search" /><input type="search" aria-label="Search what was said" placeholder="Search what was said" value={search} onChange={(e) => setSearch(e.target.value)} maxLength={100} /></label>
      <Problem>{error}</Problem>
      {data && !data.length && (q ? <p className="quiet">Nothing found.</p> : <>
        <p className="quiet">You haven't talked yet. Type below, or touch his pad and speak. Or try one of these:</p>
        <div className="row">{IDEAS.map((i) => <button key={i} className="pill" onClick={() => onSay(i)}>{i}</button>)}</div>
      </>)}
      <ol className="entries">{(data ?? []).flatMap((e, i, list) => {
        const day = new Date(e.ts), before = list[i - 1];
        const first = !before || new Date(before.ts).toDateString() !== day.toDateString();
        return [first && <li key={day.toDateString()} className="day">{dayTitle(day)}</li>, <Entry key={e.id} e={e} />];
      })}</ol>
      {data && data.length >= limit && limit < 200 && <button className="pill" onClick={() => setLimit(200)}>Show older</button>}
    </>
  );
}

function Numbers() {
  const entries = useLive((l) => l.entries);
  const [days, setDays] = useState(7);
  const { data: a, error } = useLoad<Analytics>(`/analytics?days=${days}`, entries);
  return (
    <Section title="How you two talk" side={<Choice label="Days" value={days} onChange={setDays} options={[[1, "Day"], [7, "Week"], [30, "Month"]]} />}>
      <Problem>{error}</Problem>
      {a && (a.commands ? <>
        <dl className="tiles">
          <div><dt>Times you talked</dt><dd>{a.commands}</dd></div>
          <div><dt>By voice</dt><dd>{a.spoken}</dd></div>
          <div><dt>Not understood</dt><dd>{a.not_understood}</dd></div>
          <div><dt>Errors</dt><dd>{a.errors}</dd></div>
          <div><dt>Usual answer, typed</dt><dd>{seconds(a.typed_ms.median)}</dd></div>
          <div><dt>Usual answer, spoken</dt><dd>{seconds(a.voice_ms.median)}</dd></div>
        </dl>
        <Bars label="What you talked about" rows={a.commands_by_type.map((c) => ({ name: TYPES[c.name] ?? String(c.name), count: c.count }))} />
        <Bars label="Faces he made" rows={a.faces.map((c) => ({ name: FACES[c.name] ?? String(c.name), count: c.count }))} />
      </> : <p className="quiet">Nobody talked to Dost in this time.</p>)}
      <a className="pill quiet-link" href="/export/interactions.csv" download><Icon name="download" />Everything that was said as a table (CSV)</a>
    </Section>
  );
}
