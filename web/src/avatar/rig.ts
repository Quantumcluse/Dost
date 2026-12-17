/**
 * Moves the drawing in Dost.tsx. One loop for everything: springs take each number to where the
 * expression wants it, and small movements (breathing, blinking, looking around, swaying to
 * music, speaking) are laid on top. Works on the SVG directly; React only draws it once.
 */
import type { SpeechEvent } from "../live/client";
import { eyePath, type Look, mouthAt, mouthPath, type Pose, REST } from "./poses";

const KEYS = Object.keys(REST) as (keyof Pose)[];
/** Eyes and mouth are quick, the head has some weight, the arms are the slowest. */
const STIFF: Partial<Record<keyof Pose, number>> = {
  eye: 420, lid: 320, glyph: 360, bend: 300, wide: 300, gazeX: 260, gazeY: 260, pupilX: 220, pupilY: 220,
  tilt: 90, headX: 90, headY: 110, lean: 70, armL: 80, armR: 80, elbowL: 95, elbowR: 95, headphones: 120,
};
/** Numbers that go from 0 to 1 instead of being pixels or degrees. */
const SMALL = { lid: 1, slant: 1, right: 1, pupil: 1, brow: 1, bend: 1, open: 1, smirk: 1, wave: 1, glyph: 1, cheeks: 1, headphones: 1, ears: 1, dots: 1, zzz: 1, sweat: 1, question: 1 };
const SWAY_S = 2;           // like the small screen: the same slow sway for every song
const EYE_X = 43, EYE_W = 34;

export type RigInput = {
  look: Look;
  speech: { event: SpeechEvent; at: number } | null;
  asleep: boolean;
  music: boolean;
  listening: boolean;
};

const between = (a: number, b: number) => a + Math.random() * (b - a);

export class Rig {
  private now = { ...REST };
  private speed = Object.fromEntries(KEYS.map((k) => [k, 0])) as Pose;
  private part: Record<string, SVGElement> = {};
  private time = 0;
  private nextBlink = 2;
  private blinkAt = -1;
  private twice = false;
  private nextGaze = 3;
  private gaze = { x: 0, y: 0 };
  private nextSwing = 6;
  private swingAt = -10;
  private sway = 0;                 // how strongly he moves to the music now, 0 to 1
  private voice = 0;
  private pointer: { x: number; y: number; at: number } | null = null;

  constructor(svg: Element, private input: () => RigInput, private still = false) {
    svg.querySelectorAll<SVGElement>("[data-part]").forEach((e) => { this.part[e.dataset.part!] = e; });
  }

  /** Something quick is going on: draw every frame. Otherwise half of them are enough. */
  get lively() {
    return this.blinkAt >= 0 || !!this.input().speech || KEYS.some((k) => Math.abs(this.speed[k]) > (k in SMALL ? 0.4 : 12));
  }

  /** Where the pointer is seen from his face, each way from -1 to 1. */
  lookAt(x: number, y: number) { this.pointer = { x, y, at: this.time }; }

  step(dt: number) {
    dt = Math.min(dt, 0.05);
    this.time += dt;
    const i = this.input(), t = this.time, goal = { ...i.look.pose };
    if (this.still) {
      this.now = goal;
      if (i.speech) this.now.open = Math.max(0.35, goal.open);
      this.draw(i, 0, 1);
      return;
    }

    const awake = !i.asleep && i.look.pose.eye > 10;
    if (awake) {
      if (t > this.nextGaze) {
        const away = Math.random() < 0.55;
        this.gaze = away ? { x: between(-1, 1), y: between(-0.6, 0.5) } : { x: 0, y: 0 };
        this.nextGaze = t + (away ? between(0.8, 2.6) : between(2.5, 7));
      }
      const seen = this.pointer && t - this.pointer.at < 2.5 ? this.pointer : null;
      const g = i.listening || i.speech ? { x: 0, y: 0 } : (seen ?? this.gaze);
      const free = goal.pupil > 0.5 ? 0.25 : 1;       // faces that look somewhere on purpose keep doing so
      goal.gazeX += g.x * 9 * free;
      goal.gazeY += g.y * 7 * free;
      goal.headX += g.x * 5 * free;
      goal.tilt += g.x * 2.2 * free;
    }

    for (const k of KEYS) {                             // springs, with a little overshoot
      const stiff = STIFF[k] ?? 160, damp = 2 * Math.sqrt(stiff) * 0.72;
      for (let n = 0; n < 2; n++) {
        this.speed[k] += (stiff * (goal[k] - this.now[k]) - damp * this.speed[k]) * (dt / 2);
        this.now[k] += this.speed[k] * (dt / 2);
      }
    }

    let blink = 1;
    if (awake && goal.glyph < 0.5) {
      if (this.blinkAt < 0 && t > this.nextBlink) this.blinkAt = t;
      if (this.blinkAt >= 0) {
        const p = (t - this.blinkAt) / 0.17;
        blink = p >= 1 ? 1 : Math.max(0.06, Math.abs(2 * p - 1));
        if (p >= 1) {
          this.blinkAt = -1;
          this.twice = !this.twice && Math.random() < 0.18;
          this.nextBlink = t + (this.twice ? 0.12 : between(2.4, 6.2));
        }
      }
    } else this.blinkAt = -1;

    this.sway += ((i.music ? 1 : 0) - this.sway) * Math.min(1, dt * 2.5);
    this.draw(i, t, blink);
  }

  private set(part: string, name: string, value: string | number) {
    const e = this.part[part], v = String(value);
    if (e && e.getAttribute(name) !== v) e.setAttribute(name, v);
  }

  private draw(i: RigInput, t: number, blink: number) {
    const p = this.now, f = (n: number) => n.toFixed(2);
    const breath = this.still ? 0 : Math.sin((t * 2 * Math.PI) / (i.asleep ? 5.2 : 3.8)) * (i.asleep ? 1.5 : 1);
    const beat = Math.sin((t * 2 * Math.PI) / SWAY_S) * this.sway;
    const bob = Math.abs(Math.cos((t * 2 * Math.PI) / SWAY_S)) * this.sway;

    const heard = i.speech ? mouthAt(i.speech.event.loudness, i.speech.event.step_ms, performance.now() - i.speech.at) : 0;
    this.voice += (heard - this.voice) * (this.still ? 1 : 0.5);
    const v = this.still ? 0 : this.voice;

    this.set("body", "transform", `rotate(${f(p.lean * 0.6 + beat * 1.4)}) scale(1 ${f(1 + breath * 0.008)})`);
    this.set("head", "transform",
      `translate(${f(p.headX + beat * 8)} ${f(p.headY - breath * 1.7 + bob * 4 - v * 2.5)}) rotate(${f(p.tilt + p.lean + beat * 4.5)} 0 -135)`);
    this.set("antenna", "transform", `rotate(${f(-p.tilt * 0.5 - this.speed.tilt * 0.12 - beat * 7)} 0 -336)`);
    for (const side of ["earL", "earR"]) this.set(side, "opacity", f(Math.max(0, p.ears) * (0.65 + 0.35 * Math.sin(t * 5))));

    this.set("face", "transform", `translate(${f(p.gazeX)} ${f(p.gazeY)})`);
    const eyes = Math.max(0, 1 - 2 * p.glyph), art = Math.max(0, 2 * p.glyph - 1);
    const h = Math.max(4, p.eye * blink);
    const cut = p.slant * 15 * blink;
    this.set("eyeL", "d", eyes ? eyePath(EYE_W, Math.max(4, h * eyes), p.lid * blink, 0, cut) : "");
    this.set("eyeR", "d", eyes ? eyePath(EYE_W * (1 + (p.right - 1) * 0.7), Math.max(4, h * eyes * p.right), p.lid * blink, cut, 0) : "");
    for (const [side, s] of [["pupilL", 1], ["pupilR", p.right]] as const) {
      this.set(side, "r", f(Math.max(0, p.pupil) * 6.5 * s * (blink > 0.5 && eyes > 0.8 ? 1 : 0)));
      this.set(side, "transform", `translate(${f(p.pupilX)} ${f(p.pupilY + p.lid * 12)})`);
    }
    for (const g of ["arch", "squeeze", "heart", "cross"] as const) {
      const on = art > 0 && i.look.glyph === g;
      const pulse = g === "heart" ? 1 + 0.08 * Math.sin(t * 5) : 1;
      for (const [side, x] of [["L", -EYE_X], ["R", EYE_X]] as const) {
        this.set(g + side, "opacity", on ? 1 : 0);
        if (on) this.set(g + side, "transform", `translate(${x} -10) scale(${f(art * pulse)} ${f(art * pulse)})`);
      }
    }
    this.set("browL", "opacity", f(Math.max(0, Math.min(1, p.brow))));
    this.set("browR", "opacity", f(Math.max(0, Math.min(1, p.brow))));
    this.set("browL", "transform", `translate(${-EYE_X} ${f(-42 + p.browY)}) rotate(${f(p.browTurn)})`);
    this.set("browR", "transform", `translate(${EYE_X} ${f(-42 + p.browY + p.browRight)}) rotate(${f(-p.browTurn + p.browRight * 0.9)})`);

    const laugh = i.look.glyph === "squeeze" && p.glyph > 0.5 && !this.still ? 0.12 * Math.sin(t * 16) : 0;
    this.set("mouth", "d", mouthPath({
      ...p, bend: p.bend * (1 - v * 0.35), wide: Math.max(p.wide, v > 0.05 ? 30 : 0) * (1 - v * 0.14),
      open: Math.max(0, Math.max(p.open + laugh, v * 0.85)),
    }));
    this.set("cheeks", "opacity", f(Math.max(0, p.cheeks * 0.55)));

    const tap = this.sway * Math.max(0, Math.sin((t * 4 * Math.PI) / SWAY_S)) * 7, talk = v * 9;
    const wait = i.asleep ? 0 : breath * 0.8;
    const giggle = laugh * 40;
    for (const [side, a, e] of [["L", p.armL, p.elbowL], ["R", p.armR, p.elbowR]] as const) {
      this.set("arm" + side, "transform", `rotate(${f(a + wait + giggle + (side === "R" ? talk + tap : 0))})`);
      this.set("elbow" + side, "transform", `translate(0 46) rotate(${f(-e - (side === "R" ? talk : 0))})`);
    }

    if (t > this.nextSwing) { this.swingAt = t; this.nextSwing = t + between(9, 22); }
    const since = t - this.swingAt;
    const swing = !this.still && since < 5 && !i.asleep ? Math.sin(since * 3.4) * 9 * Math.sin((since / 5) * Math.PI) : 0;
    this.set("legL", "transform", `translate(-31 6) rotate(${f(3 + swing + beat * 5)})`);
    this.set("legR", "transform", `translate(31 6) rotate(${f(-3 - swing + beat * 5)})`);

    const phones = Math.max(0, Math.min(1.05, p.headphones));
    this.set("headphones", "opacity", phones > 0.02 ? 1 : 0);
    this.set("headphones", "transform", `translate(0 ${f((1 - phones) * -190)})`);

    for (let n = 0; n < 3; n++) {
      const on = ((t * 2.5) % 4) > n + 0.5 || this.still;
      this.set(`dot${n}`, "r", f(Math.max(0, p.dots) * (on ? 6 : 2.5)));
      const z = this.still ? 0.3 + n * 0.25 : (t / 3.6 + n / 3) % 1;
      this.set(`z${n}`, "opacity", f(Math.max(0, p.zzz) * Math.sin(z * Math.PI)));
      this.set(`z${n}`, "transform", `translate(${f(112 + z * 46 + Math.sin(z * 7) * 6)} ${f(-300 - z * 70)}) scale(${f(0.7 + z * 0.7)})`);
      const m = this.still ? 0.35 + n * 0.2 : (t / 4.2 + n / 3) % 1, left = n === 1;
      this.set(`note${n}`, "opacity", f(this.sway * Math.sin(m * Math.PI) * 0.95));
      this.set(`note${n}`, "transform",
        `translate(${f((left ? -1 : 1) * (160 + n * 8 + m * 18) + Math.sin(m * 8 + n) * 9)} ${f(-215 - m * 130)}) rotate(${f(Math.sin(m * 6) * 12)})`);
    }
    const drip = this.still ? 0.4 : (t / 2.4) % 1;
    this.set("sweat", "opacity", f(Math.max(0, p.sweat) * Math.sin(drip * Math.PI)));
    this.set("sweat", "transform", `translate(98 ${f(-300 + drip * 46)})`);
    this.set("question", "opacity", f(Math.max(0, p.question)));
    this.set("question", "transform", `translate(134 -318) rotate(${f(8 + Math.sin(t * 2.4) * 7)}) scale(${f(Math.max(0, p.question))})`);
    if (this.still) this.sway = i.music ? 1 : 0;
  }
}
