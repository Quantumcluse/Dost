import { useState } from "react";
import { del, type Focus, post } from "../live/client";
import { useLive } from "../live/store";
import { countdown } from "../ui/format";
import { useAction, useLoad, useTick } from "../ui/hooks";
import { Icon, Problem, Section } from "../ui/parts";

const R = 92, ROUND = 2 * Math.PI * R;

/** One timer or focus session at a time, also when started by voice. A new one replaces it. */
export function Time() {
  const timer = useLive((l) => l.state?.timer);
  const now = useTick(!!timer, 250);
  const { busy, error, run } = useAction();
  const [minutes, setMinutes] = useState("");
  const start = (m: number, kind: "timer" | "focus") => run(() => post("/timer", { minutes: m, kind }));

  if (timer) {
    const left = timer.ends_at - now / 1000, done = Math.max(0, Math.min(1, 1 - left / timer.total_s));
    return (
      <>
        <div className="clock">
          <svg viewBox="-110 -110 220 220" aria-hidden="true">
            <circle className="clock-track" r={R} />
            <circle className="clock-done" r={R} strokeDasharray={`${done * ROUND} ${ROUND}`} transform="rotate(-90)" />
          </svg>
          <div><span className="kicker">{timer.kind === "focus" ? "Focus" : "Timer"}</span><b role="timer">{countdown(left)}</b>
            <span className="quiet">of {countdown(timer.total_s)}</span></div>
        </div>
        {timer.kind === "focus" && <p className="quiet center">While you focus he keeps his little moments to himself and shows the time left on his screen.</p>}
        <button className="pill center" disabled={busy} onClick={() => run(() => del("/timer"))}><Icon name="close" />Stop {timer.kind === "focus" ? "focusing" : "the timer"}</button>
        <Problem>{error}</Problem>
        {timer.kind === "focus" && <YourFocus again={timer.ends_at} />}
      </>
    );
  }
  return (
    <>
      <Section title="Focus">
        <p className="quiet">He keeps quiet and shows the time left on his screen. He tells you when it's over.</p>
        <div className="row">{[25, 50].map((m) => <button key={m} className="pill solid" disabled={busy} onClick={() => start(m, "focus")}>{m} minutes</button>)}</div>
      </Section>
      <YourFocus again={0} />
      <Section title="Timer">
        <div className="row">{[1, 5, 10, 15, 30].map((m) => <button key={m} className="pill" disabled={busy} onClick={() => start(m, "timer")}>{m} min</button>)}</div>
        <form className="row" onSubmit={(e) => { e.preventDefault(); if (+minutes > 0) start(+minutes, "timer"); }}>
          <label className="field grow"><span>Minutes</span><input type="number" min={1} max={720} step="any" value={minutes} onChange={(e) => setMinutes(e.target.value)} /></label>
          <button className="pill solid end" disabled={busy || !(+minutes > 0)}>Start</button>
        </form>
      </Section>
      <p className="quiet">You can also say "set a timer for 10 minutes" or "start a focus session".</p>
      <Problem>{error}</Problem>
    </>
  );
}

/** 95 minutes -> "1 h 35 min". */
export function minutes(seconds: number) {
  const m = Math.round(seconds / 60), h = Math.floor(m / 60);
  return h ? `${h} h${m % 60 ? ` ${m % 60} min` : ""}` : `${m} min`;
}

/** How much you focused today and on each of the last seven days, from the focus sessions. */
function YourFocus({ again }: { again: number }) {
  const f = useLoad<Focus>("/focus", again).data;
  if (!f) return null;
  const most = Math.max(...f.days.map((d) => d.seconds), 25 * 60);
  const name = (iso: string, long = false) => new Date(`${iso}T12:00`).toLocaleDateString([], { weekday: long ? "long" : "narrow" });
  return (
    <Section title="Your focus">
      <div className="focus-sum">
        <p><span className="kicker">Today</span><b>{minutes(f.today_s)}</b></p>
        <p><span className="kicker">Last 7 days</span><b>{minutes(f.week_s)}</b></p>
      </div>
      <ol className="focus-days">
        {f.days.map((d, i) => {
          const today = i === f.days.length - 1;
          const said = `${today ? "Today" : name(d.day, true)}: ${d.seconds ? minutes(d.seconds) : "none"}${d.sessions ? `, ${d.sessions} ${d.sessions === 1 ? "session" : "sessions"}` : ""}`;
          return (
            <li key={d.day} className={today ? "today" : undefined} title={said}>
              <span className="sr-only">{said}</span>
              <i aria-hidden="true" style={{ height: `${d.seconds ? Math.max(6, (d.seconds / most) * 100) : 0}%` }} />
              <small aria-hidden="true">{name(d.day)}</small>
            </li>
          );
        })}
      </ol>
      {!f.week_s && <p className="quiet">Your focus sessions add up here.</p>}
    </Section>
  );
}
