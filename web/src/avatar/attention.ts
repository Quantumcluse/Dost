/**
 * Where the interface would like Dost to look: at an open pane, or down at the line you type in.
 * Read 60 times a second by the rig, so it doesn't go through React.
 */
export type Attention = { x: number; y: number } | null;

let attention: Attention = null;
const wants = new Map<string, Attention>();

/** One reason to look somewhere. The newest reason that still holds wins. */
export function attend(reason: string, where: Attention) {
  wants.delete(reason);
  if (where) wants.set(reason, where);
  attention = [...wants.values()].pop() ?? null;
}

export const getAttention = () => attention;
