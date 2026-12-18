import { type CSSProperties, type ReactNode, useEffect, useRef } from "react";
import { Icon, type IconName } from "./parts";

/** Everything that can be opened. Each opens on the side where its satellite floats. */
export const LENSES = {
  room: { title: "Room", icon: "room", side: "left" },
  time: { title: "Timer", icon: "time", side: "left" },
  music: { title: "Music", icon: "music", side: "right" },
  memory: { title: "Memory", icon: "memory", side: "right" },
  device: { title: "Device", icon: "device", side: "right" },
  settings: { title: "Settings", icon: "settings", side: "right" },
  help: { title: "Help", icon: "help", side: "right" },
} satisfies Record<string, { title: string; icon: IconName; side: "left" | "right" }>;
export type LensId = keyof typeof LENSES;

/**
 * A piece of glass beside Dost with one thing in it. It grows out of the satellite that opened it,
 * and the small beads at its top go straight to the others.
 */
export function Lens({ id, onOpen, children }: { id: LensId; onOpen: (id: LensId | null) => void; children: ReactNode }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, [id]);
  return (
    <aside className="lens glass" aria-labelledby="lens-title" style={{ viewTransitionName: `lens-${id}` } as CSSProperties}>
      <header>
        <span className="lens-icon"><Icon name={LENSES[id].icon} /></span>
        <h2 id="lens-title" ref={heading} tabIndex={-1}>{LENSES[id].title}</h2>
        <nav className="beads" aria-label="Open something else">
          {(Object.keys(LENSES) as LensId[]).filter((l) => l !== id).map((l) => (
            <button key={l} className="bead" aria-label={LENSES[l].title} title={LENSES[l].title} onClick={() => onOpen(l)}><Icon name={LENSES[l].icon} /></button>
          ))}
        </nav>
        <button className="round close" aria-label="Close" onClick={() => onOpen(null)}><Icon name="close" /></button>
      </header>
      <div className="lens-body" key={id}>{children}</div>
    </aside>
  );
}
