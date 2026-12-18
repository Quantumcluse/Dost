import { type CSSProperties, type ReactNode, useEffect, useRef } from "react";
import { useLiquid } from "./liquid";
import { Icon, type IconName } from "./parts";

/**
 * Everything that can be opened. The four of the dock open beside him on their own side; the three
 * at the top open under their buttons. A pane never covers him: he steps aside if he has to.
 */
export const PANES = {
  music: { title: "Music", icon: "music", side: "left" },
  room: { title: "Room", icon: "room", side: "left" },
  play: { title: "Play", icon: "game", side: "left" },
  memory: { title: "Memory", icon: "memory", side: "right" },
  time: { title: "Focus and timers", icon: "time", side: "right" },
  device: { title: "Device", icon: "device", side: "right" },
  settings: { title: "Settings", icon: "settings", side: "right" },
  help: { title: "Help", icon: "help", side: "right" },
} satisfies Record<string, { title: string; icon: IconName; side: "left" | "right" }>;
export type PaneId = keyof typeof PANES;
export const TOP: PaneId[] = ["device", "settings", "help"];

/** A pane of glass with one thing in it. It grows out of what opened it and fits what it holds. */
export function Pane({ id, onClose, children }: { id: PaneId; onClose: () => void; children: ReactNode }) {
  const heading = useRef<HTMLHeadingElement>(null);
  const glass = useRef<HTMLElement>(null);
  useLiquid(glass, { bend: 34, blur: 22, rim: 26 });
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, [id]);
  return (
    <aside ref={glass} className="pane glass" data-pane={id} data-top={TOP.includes(id)} aria-labelledby="pane-title" style={{ viewTransitionName: `pane-${id}` } as CSSProperties}>
      <header>
        <span className="pane-icon"><Icon name={PANES[id].icon} /></span>
        <h2 id="pane-title" ref={heading} tabIndex={-1}>{PANES[id].title}</h2>
        <button className="round close" aria-label="Close" onClick={onClose}><Icon name="close" /></button>
      </header>
      <div className="pane-body" key={id}>{children}</div>
    </aside>
  );
}
