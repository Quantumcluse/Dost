/**
 * Every expression of Dost as numbers. The rig moves from one set of numbers to the next with
 * springs, so any expression can turn into any other without a separate animation for each pair.
 * The faces match the ones firmware/dost/faces.cpp draws on the small screen.
 */
import type { Face, State } from "../live/client";

export const REST = {
  // head
  tilt: 0, headX: 0, headY: 0, lean: 0,
  // eyes: height, how far the upper lid is down, slant of the upper edge (angry > 0), size of the right one
  eye: 46, lid: 0, slant: 0, right: 1, gazeX: 0, gazeY: 0, pupil: 0, pupilX: 0, pupilY: 0,
  // brows: how visible, height, angle; the right one can go its own way
  brow: 0, browY: 0, browTurn: 0, browRight: 0,
  // mouth: bend (smile > 0), width, open, one raised corner, wave
  bend: 0.1, wide: 46, open: 0, smirk: 0, wave: 0,
  // eyes replaced by a drawing (glyph below), from 0 to 1
  glyph: 0,
  cheeks: 0,
  // arms: shoulder and elbow, in degrees away from the body
  armL: 17, elbowL: -12, armR: 17, elbowR: -12,
  headphones: 0, ears: 0, dots: 0, zzz: 0, sweat: 0, question: 0,
  // ear fins, in degrees up from where they rest; the right one can go its own way
  perk: 0, perkR: 0,
};
export type Pose = typeof REST;
export type Glyph = "arch" | "squeeze" | "heart" | "cross";
/** glasses: Saathi's faces, which are always drawn with his glasses on. */
export type Look = { pose: Pose; glyph: Glyph; glasses?: boolean };

const look = (change: Partial<Pose>, glyph: Glyph = "arch"): Look => ({ pose: { ...REST, ...change }, glyph });
const saathi = (change: Partial<Pose>, glyph: Glyph = "arch"): Look => ({ ...look(change, glyph), glasses: true });

export const FACES: Record<Face, Look> = {
  neutral: look({}),
  happy: look({ bend: 0.95, wide: 58, cheeks: 0.8, headY: -4, armL: 24, armR: 24, perk: 12 }),
  sad: look({ eye: 36, bend: -0.75, wide: 40, gazeY: 7, headY: 10, tilt: -4, brow: 1, browY: -2, browTurn: -14, armL: 9, armR: 9, elbowL: -4, elbowR: -4, perk: -46 }),
  sleepy: look({ eye: 5, bend: 0, wide: 22, gazeY: 8, headY: 16, tilt: 7, lean: 2, zzz: 1, armL: 10, armR: 10, elbowL: -4, elbowR: -4, perk: -56 }),
  confused: look({ right: 0.66, bend: 0, wide: 54, wave: 1, tilt: 9, brow: 1, browRight: -8, browTurn: 3, question: 1, armR: 118, elbowR: -42, perkR: 28, perk: -6 }),
  hot: look({ eye: 28, bend: 0.1, wide: 24, open: 0.55, sweat: 1, headY: 7, cheeks: 1, armL: 30, armR: 30, elbowL: 6, elbowR: 6, perk: -28 }),
  listening: look({ eye: 56, bend: 0.2, wide: 16, open: 0.3, ears: 1, headY: -6, tilt: -5, lean: 3, brow: 1, browY: -6, armR: 125, elbowR: -28, perk: 26 }),
  offline: look({ glyph: 1, bend: 0, wide: 46, headY: 12, armL: 8, armR: 8, perk: -60 }, "cross"),
  angry: look({ eye: 40, slant: 1, bend: -0.7, wide: 40, brow: 1, browY: 5, browTurn: 20, headY: 4, armL: 48, armR: 48, elbowL: 100, elbowR: 100, perk: -34 }),
  music: look({ glyph: 1, bend: 0.75, wide: 38, headphones: 1, cheeks: 0.5 }, "arch"),
  joke: look({ bend: 0.6, wide: 46, smirk: 0.5, brow: 1, browY: -7, pupil: 1, pupilX: 3, tilt: 4, armR: 80, elbowR: -70, perk: 6, perkR: 14 }),
  laugh: look({ glyph: 1, bend: 0.42, wide: 62, open: 0.8, cheeks: 1, headY: -2, armL: 35, armR: 35, elbowL: 100, elbowR: 100, perk: 16 }, "squeeze"),
  smug: look({ eye: 40, lid: 0.36, pupil: 1, pupilX: 8, bend: 0.12, wide: 48, smirk: 1, brow: 1, browRight: -9, browTurn: -2, tilt: -5, armL: 50, elbowL: 102, armR: 50, elbowR: 102, perk: -8, perkR: 16 }),
  curious: look({ eye: 40, right: 1.28, pupil: 1, pupilX: 5, pupilY: -6, bend: 0.1, wide: 14, open: 0.28, brow: 0.6, browRight: -9, tilt: 10, lean: 4, headY: -4, perk: 18, perkR: 8 }),
  thinking: look({ pupil: 1, pupilX: 6, pupilY: -9, bend: 0, wide: 0, dots: 1, tilt: -6, armR: 70, elbowR: 220, perk: 2, perkR: -14 }),
  love: look({ glyph: 1, bend: 1, wide: 56, cheeks: 1, headY: -6, tilt: 4, armL: 70, elbowL: 218, armR: 70, elbowR: 218, perk: 18 }, "heart"),
  // Saathi, the study personality: the same Dost with his glasses on
  saathi: saathi({ eye: 40, bend: 0.12, wide: 30, smirk: 0.25, brow: 0.5, browY: -2 }),
  saathi_read: saathi({ eye: 26, gazeX: -4, gazeY: 9, bend: 0.08, wide: 22, headY: 6, tilt: 3, armL: 62, elbowL: 96, armR: 62, elbowR: 96, perk: -4 }),
  saathi_think: saathi({ pupil: 1, pupilX: 6, pupilY: -9, bend: 0, wide: 0, dots: 1, tilt: -6, armR: 70, elbowR: 220, perk: 2, perkR: -14 }),
  saathi_write: saathi({ eye: 28, gazeX: 5, gazeY: 8, bend: 0.05, wide: 20, smirk: 0.3, headY: 6, tilt: -4, armR: 55, elbowR: 70 }),
  saathi_smug: saathi({ eye: 40, lid: 0.4, pupil: 1, pupilX: 8, bend: 0.12, wide: 40, smirk: 1, brow: 1, browRight: -12, browTurn: -2, tilt: -5, perkR: 16 }),
  saathi_shock: saathi({ eye: 58, bend: 0, wide: 22, open: 0.7, headY: -6, brow: 1, browY: -10, sweat: 1, armL: 40, elbowL: 120, armR: 40, elbowR: 120, perk: 30, perkR: 30 }),
  // the transformation: eyes squeezed, arms up, while the figure spins (styles/dost.css)
  transform: look({ glyph: 1, bend: 0.4, wide: 30, open: 0.6, headY: -10, armL: 120, elbowL: 60, armR: 120, elbowR: 60, perk: 40, perkR: 40 }, "squeeze"),
};

/** What the virtual Dost does with the state. The face is always the one on the desk. */
export function lookFor(state: State | null, connection: "starting" | "on" | "lost"): Look {
  if (!state || connection === "lost") return connection === "starting" ? FACES.neutral : FACES.offline;
  return FACES[state.face] ?? FACES.neutral;
}

/** How open the mouth is at a moment of speech, from 0 to 1. */
export function mouthAt(loudness: number[], step_ms: number, elapsed_ms: number): number {
  const at = elapsed_ms / step_ms, i = Math.floor(at);
  if (i < 0 || i >= loudness.length) return 0;
  const next = loudness[i + 1] ?? 0;
  return loudness[i] + (next - loudness[i]) * (at - i);
}

/** The mouth as one closed shape: a line when shut, a filled curve when open. */
export function mouthPath(p: Pick<Pose, "bend" | "wide" | "open" | "smirk" | "wave">): string {
  if (p.wide < 2) return "";
  const N = 12, top: string[] = [], bottom: string[] = [];
  for (let i = 0; i <= N; i++) {
    const t = (i / N) * 2 - 1, x = (t * p.wide) / 2, arc = 1 - t * t;
    const corner = p.smirk * -15 * Math.max(0, t) ** 2;
    const y = p.bend * p.wide * 0.34 * (arc - 0.5) + corner + p.wave * 4.5 * Math.sin(t * 7);
    top.push(`${x.toFixed(1)},${(y - p.open * arc * 5).toFixed(1)}`);
    bottom.unshift(`${x.toFixed(1)},${(y + p.open * Math.sqrt(arc) * 30).toFixed(1)}`);
  }
  return `M${top.join("L")}L${bottom.join("L")}Z`;
}

/** One eye around its centre. cutL and cutR lower the two upper corners. */
export function eyePath(w: number, h: number, lid: number, cutL: number, cutR: number): string {
  const r = Math.min(w / 2, h / 2, 12), x = w / 2, top = -h / 2 + h * lid, bottom = h / 2;
  const round = Math.max(0.15, 1 - lid * 2.4 - (Math.abs(cutL) + Math.abs(cutR)) / 8);
  const a = top + cutL, b = top + cutR, rt = Math.max(0.5, Math.min(r, (bottom - Math.max(a, b)) / 2) * Math.min(1, round)), rb = Math.min(r, Math.max(0.5, (bottom - Math.max(a, b)) / 2));
  return `M${-x},${a + rt}Q${-x},${a} ${-x + rt},${a}L${x - rt},${b}Q${x},${b} ${x},${b + rt}` +
    `L${x},${bottom - rb}Q${x},${bottom} ${x - rb},${bottom}L${-x + rb},${bottom}Q${-x},${bottom} ${-x},${bottom - rb}Z`;
}
