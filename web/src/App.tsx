import { type CSSProperties, type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { attend } from "./avatar/attention";
import { Dost, reducedMotion, VIEW } from "./avatar/Dost";
import { Device } from "./features/Device";
import { Help } from "./features/Help";
import { Memory } from "./features/Memory";
import { Music } from "./features/Music";
import { Room } from "./features/Room";
import { Settings } from "./features/Settings";
import { Time } from "./features/Time";
import { post, say, type SettingsReply, type Weather } from "./live/client";
import { useLive } from "./live/store";
import { Atmosphere, useSky } from "./scene/Atmosphere";
import { Satellites } from "./scene/Satellites";
import { useCover } from "./ui/cover";
import { statusLine } from "./ui/format";
import { useAction, useLoad, useTick } from "./ui/hooks";
import { Lens, LENSES, type LensId } from "./ui/Lens";
import { Icon } from "./ui/parts";
import { usePrefs } from "./ui/prefs";

const ALIAS: Record<string, LensId> = { talk: "memory", journal: "memory" };
const fromHash = (): LensId | null => {
  const h = location.hash.slice(1);
  return h in LENSES ? (h as LensId) : ALIAS[h] ?? null;
};

/** Changes the layout so that things that stay on screen glide to their new places. */
function move(change: () => void) {
  const doc = document as Document & { startViewTransition?: (f: () => void) => unknown };
  if (doc.startViewTransition && !reducedMotion()) doc.startViewTransition(() => flushSync(change));
  else change();
}

export function App() {
  const [lens, setLens] = useState<LensId | null>(fromHash);
  const quarter = useTick(true, 15 * 60_000);
  const place = useLive((l) => l.settings?.["weather.place"]);
  const weather = useLoad<Weather>("/weather", `${quarter}${place ?? ""}`);
  const sky = useSky(weather.data);
  const { run, error, setError, busy } = useAction();
  const lost = useLive((l) => l.link === "lost");
  const face = useLive((l) => (l.link === "lost" ? "offline" : l.state?.face ?? "neutral"));
  const music = useLive((l) => (l.link === "on" && l.state?.music.playing ? l.state.music.image : null));
  const cover = useCover(music);
  const { solid } = usePrefs();
  const plugged = useLive((l) => (l.link !== "on" || !l.state ? "Not running" : !l.state.device.connected ? "Not plugged in" : l.state.device.simulator ? "Practice Dost" : "Plugged in"));

  useEffect(() => {
    const back = () => move(() => setLens(fromHash()));
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);
  const open = useCallback((p: LensId | null) => {
    const was = fromHash();
    if (p === was) return;
    history.pushState(null, "", p ? `#${p}` : location.pathname + location.search);
    move(() => setLens(p));
    if (!p && was) document.querySelector<HTMLElement>(`[data-opens=${was}]`)?.focus();
  }, []);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && lens) open(null); };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [lens, open]);
  useEffect(() => {
    if (!error) return;
    const t = setTimeout(() => setError(null), 8000);
    return () => clearTimeout(t);
  }, [error, setError]);
  // he looks at what is open, as if he showed it to you
  useEffect(() => attend("lens", lens ? { x: LENSES[lens].side === "left" ? -0.75 : 0.75, y: 0.15 } : null), [lens]);

  const tell = useCallback((text: string) => { run(() => say(text)); }, [run]);
  const side = lens ? LENSES[lens].side : undefined;
  const style = cover ? ({ "--cover-a": cover[0], "--cover-b": cover[1], "--cover-c": cover[2] } as CSSProperties) : undefined;

  return (
    <div className="app" data-tone={sky.tone} data-sky={sky.part} data-light={sky.light} data-weather={sky.kind ?? undefined}
      data-link={lost ? "lost" : undefined} data-lens={lens ?? undefined} data-side={side} data-cover={cover ? "" : undefined}
      data-solid={solid || undefined} style={style}>
      <Atmosphere kind={sky.kind} part={sky.part} />
      <header className="corner">
        <p className="wordmark" aria-hidden="true">dost</p>
        <h1 className="sr-only">Dost</h1>
        <Status />
      </header>
      <nav className="tools" aria-label="More">
        {(["device", "settings", "help"] as const).map((id) => (
          <button key={id} className="tool glass" data-opens={id} aria-expanded={lens === id} aria-label={id === "device" ? `Device: ${plugged}` : LENSES[id].title}
            title={id === "device" ? plugged : LENSES[id].title} onClick={() => open(lens === id ? null : id)}
            style={{ viewTransitionName: lens === id ? undefined : `lens-${id}` } as CSSProperties}>
            <Icon name={LENSES[id].icon} />{id === "device" && <i className="dot" data-on={plugged === "Plugged in" || plugged === "Practice Dost"} />}
          </button>
        ))}
      </nav>

      <main className="stage">
        <Satellites open={lens} onOpen={open} weather={weather.data} />
        <div className="figure" data-face={face}>
          <Bubble error={error} />
          <svg className="figure-svg" viewBox={VIEW} role="group" aria-label="Dost">
            <Dost onPet={() => run(() => post("/device/pet"))} />
          </svg>
        </div>
        <TalkBar busy={busy} onSay={tell} run={run} />
      </main>

      {lens && (
        <Lens id={lens} onOpen={open}>
          {lost && lens !== "help" && <p className="quiet">The Dost program isn't running, so there is nothing live to show. This comes back by itself when you start it again.</p>}
          {!lost && lens === "room" && <Room weather={weather.data} weatherError={weather.error} />}
          {!lost && lens === "music" && <Music onSettings={() => open("settings")} />}
          {!lost && lens === "time" && <Time />}
          {!lost && lens === "memory" && <Memory onSay={tell} />}
          {!lost && lens === "device" && <Device />}
          {!lost && lens === "settings" && <Settings />}
          {lens === "help" && <Help />}
        </Lens>
      )}
    </div>
  );
}

function Status() {
  const text = useLive((l) => statusLine(l.state, l.link));
  const bad = useLive((l) => l.link === "lost" || (!!l.state && !l.state.device.connected));
  return <p className="status" role="status" data-bad={bad}>{text}</p>;
}

/** What Dost says or shows, above his head. */
function Bubble({ error }: { error: string | null }) {
  const text = useLive((l) => (l.link === "lost" ? "The program behind me has stopped. Start Dost again and I'll be right back."
    : l.state?.speech?.text || l.state?.text || ""));
  const shown = error ?? text;
  return (
    <div className="bubble-space" aria-live="polite">
      {shown && <p className="bubble glass" key={shown} data-error={!!error} data-long={shown.length > 70}>{shown}</p>}
    </div>
  );
}

const IDEAS = ["What's the weather?", "How is the room?", "Tell me a joke", "What is 15% of 80?", "Start a focus session", "Play some music"];

function TalkBar({ busy, onSay, run }: { busy: boolean; onSay: (t: string) => void; run: ReturnType<typeof useAction>["run"] }) {
  const [text, setText] = useState("");
  const [focused, setFocused] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const activity = useLive((l) => l.state?.activity), until = useLive((l) => l.state?.listen_until);
  const plugged = useLive((l) => !!l.state?.device.connected), off = useLive((l) => l.link !== "on");
  const changed = useLive((l) => l.settings);
  const saved = useLoad<SettingsReply>("/settings", off).data;
  const settings = changed ?? saved?.values;
  const listening = activity === "listening", now = useTick(listening, 200);
  const mic = plugged ? settings?.["voice.mic"] ?? "dost" : "laptop";
  useEffect(() => attend("typing", focused ? { x: 0, y: 0.9 } : null), [focused]);
  const send = (said: string) => {
    if (!said.trim() || busy || off) return;
    onSay(said.trim());
    setText("");
  };
  const submit = (e: FormEvent) => { e.preventDefault(); send(text); };
  return (
    <form className="talk glass" onSubmit={submit} data-listening={listening}>
      {focused && !text && !off && (
        <div className="ideas" role="group" aria-label="Things to say">
          {IDEAS.map((i) => <button key={i} type="button" className="idea glass" onPointerDown={(e) => e.preventDefault()} onClick={() => send(i)}>{i}</button>)}
        </div>
      )}
      {listening
        ? <p className="hearing">Speak now{until ? `, ${Math.max(0, Math.ceil(until - now / 1000))} s left` : ""}</p>
        : <input ref={input} aria-label="Say something to Dost" placeholder="Say something to Dost" value={text} maxLength={500}
          onChange={(e) => setText(e.target.value)} disabled={off} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} />}
      {activity === "speaking"
        ? <button type="button" className="round" aria-label="Stop talking" onClick={() => run(() => post("/voice/stop"))}><Icon name="stop" /></button>
        : text.trim() ? <button className="round solid" aria-label="Send" disabled={busy || off}><Icon name="send" /></button>
          : <button type="button" className="round solid mic" aria-label={`Speak to Dost with ${mic === "laptop" ? "the laptop's" : "his"} microphone`} disabled={off || listening}
            onClick={() => run(() => post("/listen", { mic, sec: Number(settings?.["voice.listen_s"] ?? 3) }))}><Icon name="mic" /></button>}
    </form>
  );
}
