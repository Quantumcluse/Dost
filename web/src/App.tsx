import { type CSSProperties, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { attend } from "./avatar/attention";
import { Dost, reducedMotion, VIEW } from "./avatar/Dost";
import { Device } from "./features/Device";
import { Help } from "./features/Help";
import { Memory, showAboutYouNext } from "./features/Memory";
import { Play } from "./features/Play";
import { Music } from "./features/Music";
import { Room } from "./features/Room";
import { Settings } from "./features/Settings";
import { Time } from "./features/Time";
import { pageWhileSpeaking, readingMs, splitPages } from "./ui/pages";
import { post, say, type Weather } from "./live/client";
import { getSpeech, useLive } from "./live/store";
import { useSky, World } from "./scene/World";
import { useCover } from "./ui/cover";
import { Dock } from "./ui/Dock";
import { Stickers } from "./ui/Stickers";
import { statusLine } from "./ui/format";
import { useAction, useLoad, useTick } from "./ui/hooks";
import { useLiquid, usePointerLight } from "./ui/liquid";
import { Pane, PANES, type PaneId, TOP } from "./ui/Pane";
import { Icon } from "./ui/parts";
import { usePrefs } from "./ui/prefs";

const ALIAS: Record<string, PaneId> = { talk: "memory", journal: "memory", timer: "time", focus: "time" };
const fromHash = (): PaneId | null => {
  const h = location.hash.slice(1);
  return h in PANES ? (h as PaneId) : ALIAS[h] ?? null;
};

/** Changes the layout so that what stays on screen glides to its new place. */
function move(change: () => void) {
  const doc = document as Document & { startViewTransition?: (f: () => void) => unknown };
  if (doc.startViewTransition && !reducedMotion()) doc.startViewTransition(() => flushSync(change));
  else change();
}

export function App() {
  const [pane, setPane] = useState<PaneId | null>(fromHash);
  const quarter = useTick(true, 15 * 60_000);
  const place = useLive((l) => l.settings?.["weather.place"]);
  const loaded = useLoad<Weather>("/weather", `${quarter}${place ?? ""}`);
  const outside = useLive((l) => (l.link === "on" ? l.state?.outside ?? null : null));
  const weather = outside ?? loaded.data;           // the program looks every few minutes; the page as a start
  const sky = useSky(weather);
  const { run, error, setError, busy } = useAction();
  const lost = useLive((l) => l.link === "lost");
  const face = useLive((l) => (l.link === "lost" ? "offline" : l.state?.face ?? "neutral"));
  const activity = useLive((l) => (l.link === "on" ? l.state?.activity : undefined));
  const focus = useLive((l) => l.link === "on" && l.state?.timer?.kind === "focus");
  const music = useLive((l) => (l.link === "on" && l.state?.music.playing ? l.state.music.image : null));
  const cover = useCover(music);
  const { solid } = usePrefs();
  const root = useRef<HTMLDivElement>(null);
  usePointerLight(root);

  useEffect(() => {
    const back = () => move(() => setPane(fromHash()));
    addEventListener("popstate", back);
    return () => removeEventListener("popstate", back);
  }, []);
  const open = useCallback((p: PaneId | null) => {
    const was = fromHash();
    if (p === was) return;
    history.pushState(null, "", p ? `#${p}` : location.pathname + location.search);
    move(() => setPane(p));
    if (!p && was) document.querySelector<HTMLElement>(`[data-opens=${was}]`)?.focus();
  }, []);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && pane) open(null); };
    addEventListener("keydown", key);
    return () => removeEventListener("keydown", key);
  }, [pane, open]);
  useEffect(() => {
    if (!error) return;
    const t = setTimeout(() => setError(null), 8000);
    return () => clearTimeout(t);
  }, [error, setError]);
  // he looks at what is open, as if he were showing it to you
  useEffect(() => attend("pane", pane ? { x: PANES[pane].side === "left" ? -0.8 : 0.8, y: TOP.includes(pane) ? -0.3 : 0.2 } : null), [pane]);

  const tell = useCallback((text: string) => { run(() => say(text)); }, [run]);
  const style = cover ? ({ "--cover-a": cover[0], "--cover-b": cover[1], "--cover-c": cover[2] } as CSSProperties) : undefined;

  return (
    <div ref={root} className="app" data-tone={sky.tone} data-sky={sky.part} data-light={sky.light} data-weather={sky.kind ?? undefined}
      data-link={lost ? "lost" : undefined} data-pane={pane ?? undefined} data-side={pane ? PANES[pane].side : undefined}
      data-cover={cover ? "" : undefined} data-activity={activity} data-focus={focus || undefined} data-solid={solid || undefined} style={style}>
      <World sky={sky} />
      <header className="top">
        <div className="brand">
          <p className="wordmark" aria-hidden="true">dost</p>
          <h1 className="sr-only">Dost</h1>
          <Status />
        </div>
        <System open={pane} onOpen={open} />
      </header>

      <main className="stage">
        <div className="figure" data-face={face}>
          <svg className="figure-svg" viewBox={VIEW} role="group" aria-label="Dost">
            <Dost onPet={() => run(() => post("/device/pet"))} />
          </svg>
        </div>
        <Stickers weather={weather} onOpen={(p) => { if (p === "memory") showAboutYouNext(); open(p); }} />
        <Bubble error={error} />
        <Dock open={pane} onOpen={open} busy={busy} onSay={tell} run={run} />
      </main>

      {pane && (
        <Pane id={pane} onClose={() => open(null)}>
          {lost && pane !== "help" && <p className="quiet">The Dost program isn't running, so there is nothing live to show. This comes back by itself when you start it again.</p>}
          {!lost && pane === "room" && <Room weather={weather} weatherError={weather ? null : loaded.error} />}
          {!lost && pane === "music" && <Music onSettings={() => open("settings")} />}
          {!lost && pane === "time" && <Time />}
          {!lost && pane === "play" && <Play />}
          {!lost && pane === "memory" && <Memory onSay={tell} />}
          {!lost && pane === "device" && <Device />}
          {!lost && pane === "settings" && <Settings />}
          {pane === "help" && <Help />}
        </Pane>
      )}
    </div>
  );
}

function Status() {
  const text = useLive((l) => statusLine(l.state, l.link));
  const bad = useLive((l) => l.link === "lost" || (!!l.state && !l.state.device.connected));
  return <p className="status" role="status" data-bad={bad}>{text}</p>;
}

/** Dost on your desk, Settings and Help: named, at the top, out of his world. */
function System({ open, onOpen }: { open: PaneId | null; onOpen: (p: PaneId | null) => void }) {
  const plugged = useLive((l) => (l.link !== "on" || !l.state ? "Not running" : !l.state.device.connected ? "Not plugged in" : l.state.device.simulator ? "Practice Dost" : "Plugged in"));
  const glass = useRef<HTMLElement>(null);
  useLiquid(glass, { bend: 22 });
  return (
    <nav ref={glass} className="system glass" aria-label="Device and settings">
      {TOP.map((id) => (
        <button key={id} className="sys" data-opens={id} aria-expanded={open === id} onClick={() => onOpen(open === id ? null : id)}
          aria-label={id === "device" ? `Device: ${plugged}` : PANES[id].title} title={id === "device" ? plugged : undefined}
          style={{ viewTransitionName: open === id ? undefined : `pane-${id}` } as CSSProperties}>
          <Icon name={PANES[id].icon} /><span>{PANES[id].title}</span>
          {id === "device" && <i className="dot" data-on={plugged === "Plugged in" || plugged === "Practice Dost"} />}
        </button>
      ))}
    </nav>
  );
}

/** What Dost says, in his own voice, beside his head; a long line a page at a time. */
function Bubble({ error }: { error: string | null }) {
  const text = useLive((l) => (l.link === "lost" ? "The program behind me has stopped. Start Dost again and I'll be right back."
    : l.state?.speech?.text || (l.state?.text && l.state.text !== l.state.music.track ? l.state.text : "")));   // the song's name is on the sticker already
  const speaking = useLive((l) => !!l.state?.speech);
  const shown = error ?? text;
  const pages = useMemo(() => (shown ? splitPages(shown) : []), [shown]);
  const [page, setPage] = useState(0);
  useEffect(() => {
    setPage(0);
    if (pages.length < 2) return;
    if (speaking) {                                  // with his voice
      const follow = setInterval(() => {
        const s = getSpeech();
        if (s && s.event.text === shown) setPage(pageWhileSpeaking(pages, performance.now() - s.at, s.event.duration_ms));
      }, 150);
      return () => clearInterval(follow);
    }
    let n = 0, turn: ReturnType<typeof setTimeout>;   // taking turns, long enough to read each
    const next = () => { turn = setTimeout(() => { n = (n + 1) % pages.length; setPage(n); next(); }, readingMs(pages[n])); };
    next();
    return () => clearTimeout(turn);
  }, [pages, speaking, shown]);
  const now = pages[Math.min(page, pages.length - 1)] ?? "";
  const glass = useRef<HTMLParagraphElement>(null);
  useLiquid(glass, { variable: "--g-filter-clear", blur: 5, bend: 30, saturate: 1.5 });
  return (
    <div className="bubble-space" aria-live="polite">
      {now && (
        <p ref={glass} className="bubble glass clear" key={now} data-error={!!error} data-long={now.length > 60}>
          {now}
          {pages.length > 1 && <span className="bubble-page" aria-label={`page ${page + 1} of ${pages.length}`}>{page + 1}/{pages.length}</span>}
        </p>
      )}
    </div>
  );
}
