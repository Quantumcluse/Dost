import { useEffect, useRef, useState } from "react";
import type { Interaction } from "../live/client";
import { useLive } from "../live/store";
import { useLoad } from "../ui/hooks";
import { Problem } from "../ui/parts";

const IDEAS = ["What's the weather?", "How is the room?", "What is 12 times 7?", "Tell me a joke",
  "I'm happy today", "Set a timer for 10 minutes", "Play some music"];

/** Things he did without being asked. */
const OWN: Record<string, string> = {
  light_asleep: "It got dark, so I went to sleep.", light_awake: "It got bright, so I woke up.",
  idle_asleep: "It was quiet and dark, so I went to sleep.", manual_asleep: "I was sent to bed.",
  timer_done: "The timer went off.", focus_done: "A focus session ended.", welcome_back: "I said welcome back.",
};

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

const dayName = (d: Date) => d.toDateString() === new Date().toDateString() ? "Today"
  : d.toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });

export function Talk({ onSay }: { onSay: (text: string) => void }) {
  const entries = useLive((l) => l.entries);
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(40);
  const q = search.trim() ? `&search=${encodeURIComponent(search.trim())}` : "";
  const { data, error } = useLoad<Interaction[]>(`/interactions?limit=${limit}${q}`, entries);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { end.current?.scrollIntoView?.({ block: "nearest" }); }, [data?.[0]?.id]);

  return (
    <>
      <div className="ideas" role="group" aria-label="Things to say">{IDEAS.map((i) => <button key={i} onClick={() => onSay(i)}>{i}</button>)}</div>
      <label className="field"><span>Search what was said</span><input type="search" value={search} onChange={(e) => setSearch(e.target.value)} maxLength={100} /></label>
      <Problem>{error}</Problem>
      {data && !data.length && <p className="quiet">{q ? "Nothing found." : "You haven't talked yet. Type below, or touch his pad and speak."}</p>}
      {data && data.length >= limit && limit < 200 && <button className="plain" onClick={() => setLimit(200)}>Show older</button>}
      <ol className="entries">{[...(data ?? [])].reverse().flatMap((e, i, list) => {
        const day = new Date(e.ts), before = list[i - 1];
        const first = !before || new Date(before.ts).toDateString() !== day.toDateString();
        return [first && <li key={day.toDateString()} className="day">{dayName(day)}</li>, <Entry key={e.id} e={e} />];
      })}</ol>
      <div ref={end} />
    </>
  );
}
