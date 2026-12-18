import { useRef } from "react";
import { useLive } from "../live/store";
import { useLiquid } from "./liquid";
import { Icon } from "./parts";

/**
 * The song he is listening to, as a small sticker above his head: the cover, the song and who
 * made it. Pressing it opens Music. The bars only say that something is playing; they don't
 * follow the sound.
 */
export function NowPlaying({ onOpen }: { onOpen: () => void }) {
  const m = useLive((l) => (l.link === "on" ? l.state?.music : undefined));
  const glass = useRef<HTMLButtonElement>(null);
  useLiquid(glass, { bend: 24, blur: 18, rim: 18 });
  if (!m?.playing || !m.track) return null;
  return (
    <button ref={glass} type="button" className="now-playing glass" onClick={onOpen}
      aria-label={`Now playing: ${m.track}${m.artist ? ` by ${m.artist}` : ""}. Open Music`}>
      {m.image ? <img className="np-art" src={m.image} alt="" /> : <span className="np-art np-blank"><Icon name="music" /></span>}
      <span className="np-text">
        <span className="np-track">{m.track}</span>
        {m.artist && <span className="np-artist">{m.artist}</span>}
      </span>
      <span className="np-bars" aria-hidden="true"><i /><i /><i /></span>
    </button>
  );
}
