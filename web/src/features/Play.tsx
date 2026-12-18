import { useEffect, useRef } from "react";
import { post, type State } from "../live/client";
import { useLive } from "../live/store";
import { useAction } from "../ui/hooks";
import { Icon, Problem, Section } from "../ui/parts";

const HANDS = [["rock", "✊", "Rock"], ["paper", "✋", "Paper"], ["scissors", "✌️", "Scissors"]] as const;
const beat = (hand: string) => (hand === "scissors" ? "beat" : "beats");
const SIGN = Object.fromEntries(HANDS.map(([h, s]) => [h, s])) as Record<string, string>;

/** Little games on his face. The same games work with his touch pad and by voice. */
export function Play() {
  const game = useLive((l) => l.state?.game ?? null);
  const { error, run } = useAction();
  const send = (body: object) => run(() => post("/game", body));
  if (!game) {
    return (
      <>
        <Section title="Reaction">
          <p className="quiet">He says "wait…", then "NOW!" with a buzz. Tap as fast as you can, on his pad or here. Too soon doesn't count.</p>
          <button className="pill solid" onClick={() => send({ action: "start", kind: "reaction" })}><Icon name="play" />Play reaction</button>
        </Section>
        <Section title="Rock, paper, scissors">
          <p className="quiet">Tap his pad once for rock, twice for paper, three times for scissors. Or press a hand here, or just say it.</p>
          <button className="pill solid" onClick={() => send({ action: "start", kind: "rps" })}><Icon name="play" />Play rock, paper, scissors</button>
        </Section>
        <p className="quiet">You can also say "play rock paper scissors" or "test my reflexes".</p>
        <Problem>{error}</Problem>
      </>
    );
  }
  return (
    <>
      {game.kind === "reaction" ? <Reaction game={game} /> : <Rps game={game} send={send} />}
      <button className="pill center" onClick={() => send({ action: "stop" })}><Icon name="close" />Stop playing</button>
      <Problem>{error}</Problem>
    </>
  );
}

type Game = NonNullable<State["game"]>;

const SAYS: Record<string, string> = { wait: "Wait for it…", go: "NOW!", early: "Too soon!", slow: "Too slow!" };

function Reaction({ game }: { game: Game }) {
  const button = useRef<HTMLButtonElement>(null);
  // timed where it arrives, so it goes straight out: no waiting for anything else
  const tap = () => { post("/game", { action: "tap" }).catch(() => {}); };
  useEffect(() => { button.current?.focus(); }, []);
  const says = game.phase === "done" ? `${game.ms} ms` : SAYS[game.phase] ?? "";
  return (
    <div className="game reaction" data-phase={game.phase}>
      <button ref={button} className="tap-pad" onPointerDown={(e) => { e.preventDefault(); tap(); }}
        onKeyDown={(e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); tap(); } }}
        aria-label={game.phase === "go" ? "Tap now!" : game.phase === "wait" ? "Wait for now, then tap" : "Tap to play again"}>
        <b>{says}</b>
        <small>{game.phase === "wait" || game.phase === "go" ? "Tap here, press Space, or tap his pad" : "Tap to go again"}</small>
      </button>
      <p className="score" aria-live="polite">{game.best_ms !== null ? `Your best: ${game.best_ms} ms` : "No best time yet"}{game.rounds ? ` · ${game.rounds} ${game.rounds === 1 ? "round" : "rounds"}` : ""}</p>
    </div>
  );
}

function Rps({ game, send }: { game: Game; send: (b: object) => void }) {
  const last = game.last;
  return (
    <div className="game rps">
      <p className="score"><span>You <b>{game.you}</b></span><span>Dost <b>{game.me}</b></span></p>
      <p className="throw" aria-live="polite">
        {game.phase === "counting" ? "Counting your taps…"
          : last ? <><span aria-hidden="true">{SIGN[last.you]} vs {SIGN[last.me]}</span>
            <span>{last.winner === "draw" ? `Both ${last.you}. A draw.` : last.winner === "you" ? `Your ${last.you} ${beat(last.you)} his ${last.me}. You win!` : `His ${last.me} ${beat(last.me)} your ${last.you}. He wins.`}</span></>
            : "Pick one. He picks at the same moment."}
      </p>
      <div className="hands">
        {HANDS.map(([h, sign, name]) => (
          <button key={h} className="hand glass" onClick={() => send({ action: "choose", hand: h })}>
            <span aria-hidden="true">{sign}</span>{name}
          </button>
        ))}
      </div>
    </div>
  );
}
