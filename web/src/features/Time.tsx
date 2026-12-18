import { useState } from "react";
import { del, post } from "../live/client";
import { useLive } from "../live/store";
import { countdown } from "../ui/format";
import { useAction, useTick } from "../ui/hooks";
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
      </>
    );
  }
  return (
    <>
      <Section title="Focus">
        <p className="quiet">He keeps quiet and shows the time left on his screen. He tells you when it's over.</p>
        <div className="row">{[25, 50].map((m) => <button key={m} className="pill solid" disabled={busy} onClick={() => start(m, "focus")}>{m} minutes</button>)}</div>
      </Section>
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
