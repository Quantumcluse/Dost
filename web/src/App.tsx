import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { Device } from "./features/Device";
import { Help } from "./features/Help";
import { Journal } from "./features/Journal";
import { Music } from "./features/Music";
import { Room } from "./features/Room";
import { Settings } from "./features/Settings";
import { Talk } from "./features/Talk";
import { del, post, say, type SettingsReply, type Weather } from "./live/client";
import { useLive } from "./live/store";
import { Scene } from "./scene/Scene";
import { countdown, statusLine } from "./ui/format";
import { useAction, useLoad, useTick } from "./ui/hooks";
import { Icon } from "./ui/parts";

const PANELS = { talk: "Talk", room: "Room", music: "Music", journal: "Journal", device: "Device", settings: "Settings", help: "Help" };
type Panel = keyof typeof PANELS;
const fromHash = (): Panel | null => { const h = location.hash.slice(1); return h in PANELS ? (h as Panel) : null; };

export function App() {
  const [panel, setPanel] = useState<Panel | null>(fromHash);
  const quarter = useTick(true, 15 * 60_000);
  const place = useLive((l) => l.settings?.["weather.place"]);
  const weather = useLoad<Weather>("/weather", `${quarter}${place ?? ""}`);
  const heading = useRef<HTMLHeadingElement>(null), nav = useRef<HTMLElement>(null);
  const { run, error, setError, busy } = useAction();
  const lost = useLive((l) => l.link === "lost");

  useEffect(() => {
    const back = () => setPanel(fromHash());
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);
  const open = useCallback((p: Panel | null) => {
    const was = fromHash();
    history.pushState(null, "", p ? `#${p}` : location.pathname);
    setPanel(p);
    if (!p && was) nav.current?.querySelector<HTMLElement>(`[data-panel=${was}]`)?.focus();
  }, []);
  useEffect(() => { heading.current?.focus(); }, [panel]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && panel) open(null); };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [panel, open]);
  useEffect(() => {
    if (!error) return;
    const t = setTimeout(() => setError(null), 8000);
    return () => clearTimeout(t);
  }, [error, setError]);

  const tell = useCallback((text: string) => { run(() => say(text)); }, [run]);

  return (
    <div className="app" data-panel={panel ?? undefined}>
      <header className="top">
        <div className="who"><h1>Dost</h1><Status /></div>
        <Timer />
        <nav ref={nav} aria-label="Panels">{(Object.keys(PANELS) as Panel[]).map((p) => (
          <button key={p} data-panel={p} aria-expanded={panel === p} onClick={() => open(panel === p ? null : p)}>{PANELS[p]}</button>
        ))}</nav>
      </header>
      <main className="stage">
        <Scene weather={weather.data} onOpen={open} onPet={() => run(() => post("/device/pet"))} />
        <Bubble error={error} />
        <TalkBar busy={busy} onSay={tell} run={run} />
      </main>
      {panel && (
        <aside className="panel" aria-labelledby="panel-title">
          <header><h2 id="panel-title" ref={heading} tabIndex={-1}>{PANELS[panel]}</h2>
            <button className="plain" aria-label="Close" onClick={() => open(null)}><Icon name="close" /></button></header>
          <div className="panel-body" key={panel}>
            {lost && panel !== "help" && <p className="quiet">The Dost program isn't running, so there is nothing live to show. This comes back by itself when you start it again.</p>}
            {!lost && panel === "talk" && <Talk onSay={tell} />}
            {!lost && panel === "room" && <Room weather={weather.data} weatherError={weather.error} />}
            {!lost && panel === "music" && <Music onSettings={() => open("settings")} />}
            {!lost && panel === "journal" && <Journal />}
            {!lost && panel === "device" && <Device />}
            {!lost && panel === "settings" && <Settings />}
            {panel === "help" && <Help />}
          </div>
        </aside>
      )}
    </div>
  );
}

function Status() {
  const text = useLive((l) => statusLine(l.state, l.link));
  const bad = useLive((l) => l.link === "lost" || (!!l.state && !l.state.device.connected));
  return <p className="status" role="status" data-bad={bad}>{text}</p>;
}

function Timer() {
  const timer = useLive((l) => l.state?.timer);
  const now = useTick(!!timer, 250);
  if (!timer) return null;
  return (
    <div className="timer" role="timer"><span>{timer.kind === "focus" ? "Focus" : "Timer"}</span><b>{countdown(timer.ends_at - now / 1000)}</b>
      <button aria-label="Stop the timer" onClick={() => { del("/timer").catch(() => {}); }}><Icon name="close" /></button></div>
  );
}

/** What Dost says or shows, above his head. */
function Bubble({ error }: { error: string | null }) {
  const text = useLive((l) => (l.link === "lost" ? "The program behind me has stopped. Start Dost again and I'll be right back."
    : l.state?.speech?.text || l.state?.text || ""));
  const shown = error ?? text;
  return <div className="bubble-space" aria-live="polite">{shown && <p className="bubble" key={shown} data-error={!!error} data-long={shown.length > 70}>{shown}</p>}</div>;
}

function TalkBar({ busy, onSay, run }: { busy: boolean; onSay: (t: string) => void; run: ReturnType<typeof useAction>["run"] }) {
  const [text, setText] = useState("");
  const activity = useLive((l) => l.state?.activity), until = useLive((l) => l.state?.listen_until);
  const plugged = useLive((l) => !!l.state?.device.connected), off = useLive((l) => l.link !== "on");
  const changed = useLive((l) => l.settings);
  const saved = useLoad<SettingsReply>("/settings", off).data;
  const settings = changed ?? saved?.values;
  const listening = activity === "listening", now = useTick(listening, 200);
  const mic = plugged ? settings?.["voice.mic"] ?? "dost" : "laptop";
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim() || busy || off) return;
    onSay(text.trim());
    setText("");
  };
  return (
    <form className="talkbar" onSubmit={submit}>
      {listening
        ? <p className="hearing">Speak now{until ? `, ${Math.max(0, Math.ceil(until - now / 1000))} s left` : ""}</p>
        : <input aria-label="Say something to Dost" placeholder="Say something to Dost" value={text} maxLength={500} onChange={(e) => setText(e.target.value)} disabled={off} />}
      {activity === "speaking"
        ? <button type="button" aria-label="Stop talking" onClick={() => run(() => post("/voice/stop"))}><Icon name="stop" /></button>
        : text.trim() ? <button className="main" aria-label="Send" disabled={busy || off}><Icon name="send" /></button>
          : <button type="button" className="main" aria-label={`Speak to Dost with ${mic === "laptop" ? "the laptop's" : "his"} microphone`} data-listening={listening} disabled={off || listening}
            onClick={() => run(() => post("/listen", { mic, sec: Number(settings?.["voice.listen_s"] ?? 3) }))}><Icon name="mic" /></button>}
    </form>
  );
}
