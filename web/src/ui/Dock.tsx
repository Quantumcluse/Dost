import { type CSSProperties, type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import { attend } from "../avatar/attention";
import { del, post, type SettingsReply } from "../live/client";
import { useLive } from "../live/store";
import { countdown, trusted } from "./format";
import { type useAction, useLoad, useTick } from "./hooks";
import { useLiquid } from "./liquid";
import { Icon } from "./parts";
import type { PaneId } from "./Pane";

type Run = ReturnType<typeof useAction>["run"];
type Opener = { open: PaneId | null; onOpen: (p: PaneId | null) => void };

/**
 * One bar of glass at his feet. In the middle you talk to him; around it, the four things of his
 * world, each with a glance at how it is right now.
 */
export function Dock({ open, onOpen, busy, onSay, run }: Opener & { busy: boolean; onSay: (t: string) => void; run: Run }) {
  return (
    <nav className="dock" aria-label="Dost's world">
      <Side>
        <MusicItem open={open} onOpen={onOpen} />
        <RoomItem open={open} onOpen={onOpen} />
        <PlayItem open={open} onOpen={onOpen} />
      </Side>
      <Talk busy={busy} onSay={onSay} run={run} />
      <Side>
        <MemoryItem open={open} onOpen={onOpen} />
        <TimeItem open={open} onOpen={onOpen} run={run} />
      </Side>
    </nav>
  );
}

function Side({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useLiquid(ref);
  return <div ref={ref} className="dock-side glass">{children}</div>;
}

/** `name` is what it is, `label` what is written under it now, `glance` how it is now. */
function Item({ id, open, onOpen, name, label = name, glance, children, live }: Opener & { id: PaneId; name: string; label?: string; glance: string; children: ReactNode; live?: boolean }) {
  const on = open === id;
  return (
    <button className="item" data-opens={id} data-live={live || undefined} aria-expanded={on} aria-label={`${name}: ${glance}`} title={glance}
      onClick={() => onOpen(on ? null : id)} onPointerEnter={(e) => look(e.currentTarget)} onFocus={(e) => look(e.currentTarget)}
      onPointerLeave={() => attend("hover", null)} onBlur={() => attend("hover", null)}
      style={{ viewTransitionName: on ? undefined : `pane-${id}` } as CSSProperties}>
      <span className="item-face">{children}</span>
      <span className="item-label">{label}</span>
    </button>
  );
}

/** He glances at what the pointer is on. */
function look(el: Element) {
  const r = el.getBoundingClientRect();
  attend("hover", { x: Math.max(-1, Math.min(1, (r.x + r.width / 2 - innerWidth / 2) / (innerWidth / 3))), y: 0.9 });
}

function MusicItem(o: Opener) {
  const m = useLive((l) => (l.link === "on" ? l.state?.music : undefined));
  const playing = !!m?.playing && !!m.track;
  const glance = !m ? "no news" : !m.connected ? "connect Spotify" : playing ? `${m.track}${m.artist ? ` by ${m.artist}` : ""}` : "nothing playing";
  return (
    <Item id="music" name="Music" label={playing ? m!.track! : "Music"} glance={glance} live={playing} {...o}>
      {playing && m?.image ? <img className="disc" src={m.image} alt="" /> : <Icon name="music" />}
    </Item>
  );
}

function RoomItem(o: Opener) {
  const s = useLive((l) => (l.link === "on" ? l.state?.sensors : undefined));
  const t = trusted(s?.temp), h = trusted(s?.hum);
  const bad = s?.temp.status === "invalid" || s?.temp.status === "missing";
  const glance = t !== null ? `${t.toFixed(1)}°${h !== null ? `, ${h.toFixed(0)}% humidity` : ""}${s?.dark === null || s?.dark === undefined ? "" : s.dark ? ", dark" : ", bright"}` : bad ? "check the temperature sensor" : "no reading";
  return (
    <Item id="room" name="Room" glance={glance} {...o}>
      {t !== null ? <b className="item-number">{t.toFixed(0)}°</b> : <Icon name="room" />}
    </Item>
  );
}

function PlayItem(o: Opener) {
  const g = useLive((l) => (l.link === "on" ? l.state?.game ?? null : null));
  const score = g?.kind === "rps" ? `${g.you}–${g.me}` : g?.best_ms != null ? `${g.best_ms} ms` : null;
  const glance = !g ? "a little game with him" : g.kind === "rps" ? `rock, paper, scissors, you ${g.you}, Dost ${g.me}` : "the reaction game";
  return <Item id="play" name="Play" label={score ?? "Play"} glance={glance} live={!!g} {...o}><Icon name="game" /></Item>;
}

function MemoryItem(o: Opener) {
  return <Item id="memory" name="Memory" glance="his diary and everything you said" {...o}><Icon name="memory" /></Item>;
}

const R = 15, ROUND = 2 * Math.PI * R;
function TimeItem({ run, ...o }: Opener & { run: Run }) {
  const timer = useLive((l) => (l.link === "on" ? l.state?.timer ?? null : null));
  const now = useTick(!!timer, 500);
  if (!timer) return <Item id="time" name="Focus" glance="start a focus session or a timer" {...o}><Icon name="time" /></Item>;
  const left = timer.ends_at - now / 1000, part = Math.max(0, Math.min(1, left / timer.total_s));
  const name = timer.kind === "focus" ? "Focus" : "Timer";
  return (
    <span className="item-with-stop">
      <Item id="time" name={name} label={countdown(left)} glance={`${countdown(left)} left`} live {...o}>
        <svg className="item-ring" viewBox="-20 -20 40 40" aria-hidden="true">
          <circle className="track" r={R} /><circle className="left" r={R} strokeDasharray={`${part * ROUND} ${ROUND}`} transform="rotate(-90)" />
        </svg>
        <span className="sr-only" role="timer">{name}: {countdown(left)}</span>
      </Item>
      <button className="stop" aria-label={`Stop the ${timer.kind === "focus" ? "focus session" : "timer"}`} title="Stop" onClick={() => run(() => del("/timer"))}><Icon name="close" /></button>
    </span>
  );
}

const IDEAS = ["What's the weather?", "How is the room?", "Tell me a joke", "What is 15% of 80?", "Start a focus session", "Play some music"];
/** Saathi can't answer Dost's questions, so in study mode the ideas are his own. */
const SAATHI_IDEAS = ["What are my deadlines?", "How's my attendance?", "What's my GPA?", "What should I study?", "What's the time?", "Back to Dost"];

/** Where you talk to him: type, or press the microphone and speak. Shaped like your side of a conversation. */
function Talk({ busy, onSay, run }: { busy: boolean; onSay: (t: string) => void; run: Run }) {
  const [text, setText] = useState("");
  const [focused, setFocused] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const form = useRef<HTMLFormElement>(null);
  useLiquid(form, { variable: "--g-filter-clear", blur: 6, bend: 30, saturate: 1.6 });
  const activity = useLive((l) => l.state?.activity), until = useLive((l) => l.state?.listen_until);
  const plugged = useLive((l) => !!l.state?.device.connected), off = useLive((l) => l.link !== "on");
  const saathi = useLive((l) => l.link === "on" && l.state?.mode === "saathi");
  const changed = useLive((l) => l.settings);
  const saved = useLoad<SettingsReply>("/settings", off).data;
  const settings = changed ?? saved?.values;
  const listening = activity === "listening", now = useTick(listening, 200);
  const mic = plugged ? settings?.["voice.mic"] ?? "dost" : "laptop";
  useEffect(() => attend("typing", focused ? { x: 0, y: 1 } : null), [focused]);
  // typing anywhere talks to him, as long as nothing else wants the keys
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key.length !== 1 || e.ctrlKey || e.metaKey || e.altKey || t.closest("input, textarea, select, [contenteditable], .pane")) return;
      input.current?.focus();
    };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, []);
  const send = (said: string) => {
    if (!said.trim() || busy || off) return;
    onSay(said.trim());
    setText("");
  };
  const submit = (e: FormEvent) => { e.preventDefault(); send(text); };
  return (
    <form ref={form} className="talk glass clear" onSubmit={submit} data-listening={listening} data-focused={focused}>
      {focused && !text && !off && (
        <div className="ideas" role="group" aria-label="Things to say">
          {(saathi ? SAATHI_IDEAS : IDEAS).map((i) => <button key={i} type="button" className="idea glass clear" onPointerDown={(e) => e.preventDefault()} onClick={() => send(i)}>{i}</button>)}
        </div>
      )}
      {listening
        ? <p className="hearing"><i />Speak now{until ? `, ${Math.max(0, Math.ceil(until - now / 1000))} s left` : ""}</p>
        : <input ref={input} aria-label="Say something to Dost" placeholder={off ? "Dost isn't running" : saathi ? "Ask Saathi…" : "Talk to Dost…"} value={text} maxLength={500}
          onChange={(e) => setText(e.target.value)} disabled={off} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)} />}
      {activity === "speaking"
        ? <button type="button" className="round" aria-label="Stop talking" onClick={() => run(() => post("/voice/stop"))}><Icon name="stop" /></button>
        : text.trim() ? <button className="round solid" aria-label="Send" disabled={busy || off}><Icon name="send" /></button>
          : <button type="button" className="round solid mic" aria-label={`Speak to Dost with ${mic === "laptop" ? "the laptop's" : "his"} microphone`} disabled={off || listening}
            onClick={() => run(() => post("/listen", { mic, sec: Number(settings?.["voice.listen_s"] ?? 3) }))}><Icon name="mic" /></button>}
    </form>
  );
}

