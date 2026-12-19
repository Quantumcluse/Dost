/**
 * Moves the drawing in Dost.tsx. One loop for everything: springs take each number to where the
 * expression wants it, and small movements (breathing, blinking, looking around, swaying to
 * music, speaking) are laid on top. Works on the SVG directly; React only draws it once.
 */
import type { SpeechEvent } from "../live/client";
import type { Attention } from "./attention";
import { eyePath, FACES, type Look, mouthAt, mouthPath, type Pose, REST } from "./poses";

const KEYS = Object.keys(REST) as (keyof Pose)[];
/** Eyes and mouth are quick, the head has some weight, the arms are the slowest. */
const STIFF: Partial<Record<keyof Pose, number>> = {
  eye: 420, lid: 320, glyph: 360, bend: 300, wide: 300, gazeX: 260, gazeY: 260, pupilX: 220, pupilY: 220,
  tilt: 90, headX: 90, headY: 110, lean: 70, armL: 80, armR: 80, elbowL: 95, elbowR: 95, headphones: 120,
  perk: 150, perkR: 150,
};
/** Numbers that go from 0 to 1 instead of being pixels or degrees. */
const SMALL = { lid: 1, slant: 1, right: 1, pupil: 1, brow: 1, bend: 1, open: 1, smirk: 1, wave: 1, glyph: 1, cheeks: 1, headphones: 1, ears: 1, dots: 1, zzz: 1, sweat: 1, question: 1 };
const SWAY_S = 2;           // like the small screen: the same slow sway for every song
const EYE_X = 43, EYE_W = 34;
/** His arms can't be seen, only his hands, which float where the hands of these arms would be. */
export const ARM = { upper: 28, fore: 26 };
const SHOULDER = { x: 66, y: -158 };
/** Faces that make him bounce a little when they arrive. */
const BOUNCY = new Set(["happy", "laugh", "love", "joke", "smug"]);

/**
 * Putting his glasses on: his left hand goes to the pocket on his body, takes the folded glasses
 * out, lifts them to his face and gives them a small push. Taking them off is the same, backwards.
 * Each step: when (s), how much the hand follows (0 to 1), where the glasses are held, how much of
 * them is seen and how unfolded they are.
 */
const POCKET = { x: -42, y: -84 }, TEMPLE = { x: -142, y: -350 };
const SPECS: [number, number, { x: number; y: number }, number, number][] = [
  [0, 0, POCKET, 0, 0.3],
  [0.38, 1, POCKET, 0, 0.3],
  [0.6, 1, { x: -50, y: -104 }, 1, 0.32],
  [1.12, 1, TEMPLE, 1, 1],
  [1.38, 1, { x: -142, y: -356 }, 1, 1],
  [1.85, 0, TEMPLE, 1, 1],
];
export const SPECS_S = SPECS[SPECS.length - 1][0];
const ease = (x: number) => x * x * (3 - 2 * x);
/** The gesture at a moment, counted as if he were putting the glasses on. */
export function specsAt(u: number) {
  u = Math.max(0, Math.min(SPECS_S, u));
  let n = 0;
  while (n < SPECS.length - 2 && u > SPECS[n + 1][0]) n++;
  const [t0, w0, p0, o0, s0] = SPECS[n], [t1, w1, p1, o1, s1] = SPECS[n + 1];
  const k = ease((u - t0) / (t1 - t0)), mix = (a: number, b: number) => a + (b - a) * k;
  return { w: mix(w0, w1), x: mix(p0.x, p1.x), y: mix(p0.y, p1.y), seen: mix(o0, o1), size: mix(s0, s1), look: u > 0.2 && u < 0.75 ? 1 : 0 };
}

export type RigInput = {
  look: Look;
  speech: { event: SpeechEvent; at: number } | null;
  asleep: boolean;
  music: boolean;
  listening: boolean;
  /** Which personality he is in: a change to the transformation face puts his glasses on or takes them off. */
  mode?: "dost" | "saathi";
  /** Where the interface would like him to look, if anywhere. */
  attend?: Attention;
  /** The beat of the song, heard by the program; without it he sways slowly, the same for every song. */
  beat?: { bpm: number; at: number } | null;
  /** He suggested a stretch: he does it too, arms up. */
  stretching?: boolean;
};

const between = (a: number, b: number) => a + Math.random() * (b - a);
const faceOf = (look: Look) => (Object.entries(FACES).find(([, l]) => l === look)?.[0] ?? "");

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
  private sway = 0;                 // how strongly he moves to the music now, 0 to 1
  private voice = 0;
  private pointer: { x: number; y: number; at: number; over: boolean } | null = null;
  private waveAt = 0.7;             // he waves hello soon after the window opens
  private lastLook: unknown = null;
  private hop = { y: 0, v: 0 };
  private tail = { a: 0, v: 0 };
  private twitchL = -9;
  private twitchR = -9;
  private nextTwitch = 4;
  private reach = { a: 0, v: 0 };     // his hands going up over his head, for a stretch
  private specs: { at: number; on: boolean } | null = null;    // putting his glasses on or taking them off
  private carry: ReturnType<typeof specsAt> | null = null;

  constructor(svg: Element, private input: () => RigInput, private still = false) {
    svg.querySelectorAll<SVGElement>("[data-part]").forEach((e) => { this.part[e.dataset.part!] = e; });
  }

  /** Something quick is going on: draw every frame. Otherwise half of them are enough. */
  get lively() {
    return this.blinkAt >= 0 || !!this.input().speech || Math.abs(this.hop.v) > 20 || Math.abs(this.tail.v) > 30 || this.reach.a > 0.02 || !!this.specs || KEYS.some((k) => Math.abs(this.speed[k]) > (k in SMALL ? 0.4 : 12));
  }

  /** Where the pointer is seen from his face, each way from -1 to 1. */
  lookAt(x: number, y: number, over = false) { this.pointer = { x, y, at: this.time, over }; }

  /** A wave of the right hand. */
  wave() { this.waveAt = this.time; }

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
    if (i.look !== this.lastLook) {                     // a new face: a small hop for the happy ones
      if (this.lastLook && BOUNCY.has(faceOf(i.look))) { this.speed.headY -= 60; this.hop.v -= 230; }
      if (this.lastLook && i.look === FACES.transform && i.mode) this.specs = { at: t, on: i.mode === "saathi" };
      this.lastLook = i.look;
    }
    this.carry = null;
    if (this.specs) {
      const gone = t - this.specs.at;
      if (gone > SPECS_S + 0.8) this.specs = null;
      else {
        this.carry = specsAt(this.specs.on ? gone : SPECS_S - gone);
        goal.gazeX -= this.carry.look * 6;                // he looks down at his pocket
        goal.gazeY += this.carry.look * 10;
        goal.headY += this.carry.look * 5;
        goal.tilt += this.carry.look * 3;
      }
    }
    const waving = t - this.waveAt;
    if (awake && !this.carry && waving >= 0 && waving < 1.8 && goal.glyph < 0.5 && goal.armR < 60) {
      goal.armR = 148 + Math.sin(waving * 11) * 16;
      goal.elbowR = -26;
      goal.bend = Math.max(goal.bend, 0.7);
    }
    const stretch = awake && !!i.stretching && goal.glyph < 0.5;
    this.reach.v += ((stretch ? 1 : 0) - this.reach.a) * 70 * dt - this.reach.v * 11 * dt;
    this.reach.a += this.reach.v * dt;
    if (stretch) {                                           // a big stretch, side to side
      goal.tilt += Math.sin(t * 1.2) * 7;
      goal.headY -= 8;
      goal.lid = Math.max(goal.lid, 0.35);
      goal.perk = goal.perkR = 22;
    }
    if (awake) {
      if (t > this.nextGaze) {
        const away = Math.random() < 0.55;
        this.gaze = away ? { x: between(-1, 1), y: between(-0.6, 0.5) } : { x: 0, y: 0 };
        this.nextGaze = t + (away ? between(0.8, 2.6) : between(2.5, 7));
      }
      const seen = this.pointer && t - this.pointer.at < 2.5 ? this.pointer : null;
      const g = i.listening || i.speech ? { x: 0, y: 0 } : (i.attend ?? seen ?? this.gaze);
      if (seen?.over && !i.speech) {                     // the pointer on his head: he leans into it
        goal.tilt += seen.x * 7;
        goal.lid = Math.max(goal.lid, 0.28);
        goal.bend = Math.max(goal.bend, 0.55);
        goal.cheeks = Math.max(goal.cheeks, 0.5);
      }
      const free = (goal.pupil > 0.5 ? 0.25 : 1) * (i.attend && g === i.attend ? 1.7 : 1);   // faces that look somewhere on purpose keep doing so; the interface asks clearly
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
    // springs of their own: the whole body after a hop, and the end of the scarf
    this.hop.v += (-260 * this.hop.y - 16 * this.hop.v) * dt;
    this.hop.y += this.hop.v * dt;
    const swing = Math.sin(this.swayAngle(t, i)) * this.sway;
    const want = -this.now.tilt * 0.6 - this.now.lean * 1.5 - swing * 14 + this.hop.v * 0.05 + this.speed.headX * 0.08 + Math.sin(t * 1.3) * 2.5;
    this.tail.v += (90 * (want - this.tail.a) - 7 * this.tail.v) * dt;
    this.tail.a += this.tail.v * dt;
    if (awake && t > this.nextTwitch) {                // an ear fin twitches, like an animal's
      if (Math.random() < 0.5) this.twitchL = t; else this.twitchR = t;
      this.nextTwitch = t + between(4, 13);
    }
    this.draw(i, t, blink);
  }

  /** Where in his sway he is: one swing every two beats, so his head bobs on each beat. */
  private swayAngle(t: number, i: RigInput) {
    const b = i.beat;
    if (b && i.music && b.bpm > 0) return Math.PI * ((Date.now() / 1000 - b.at) * b.bpm) / 60;
    return (t * 2 * Math.PI) / SWAY_S;
  }

  private set(part: string, name: string, value: string | number) {
    const e = this.part[part], v = String(value);
    if (e && e.getAttribute(name) !== v) e.setAttribute(name, v);
  }

  private draw(i: RigInput, t: number, blink: number) {
    const p = this.now, f = (n: number) => n.toFixed(2);
    const breath = this.still ? 0 : Math.sin((t * 2 * Math.PI) / (i.asleep ? 5.2 : 3.8)) * (i.asleep ? 1.5 : 1);
    const angle = this.swayAngle(t, i), onBeat = i.beat && i.music ? 1.35 : 1;
    const beat = Math.sin(angle) * this.sway;
    const bob = Math.pow(Math.abs(Math.cos(angle)), onBeat > 1 ? 3 : 1) * this.sway * onBeat;   // a sharper nod on a real beat

    const heard = i.speech ? mouthAt(i.speech.event.loudness, i.speech.event.step_ms, performance.now() - i.speech.at) : 0;
    this.voice += (heard - this.voice) * (this.still ? 1 : 0.5);
    const v = this.still ? 0 : this.voice;

    // he hovers: a slow float, lower and slower while he sleeps, a hop for happy faces
    const hover = this.still ? 0 : Math.sin((t * 2 * Math.PI) / (i.asleep ? 6 : 3.4)) * (i.asleep ? 3 : 7) + bob * 5;
    const y = -hover + this.hop.y + (i.asleep ? 22 : 0);
    this.set("float", "transform", `translate(0 ${f(y)})`);
    const height = Math.max(0, 54 - y);
    this.set("shadow", "transform", `scale(${f(1.25 - height / 220)})`);
    this.set("shadow", "opacity", f(Math.max(0.25, Math.min(1, 1.5 - height / 110))));

    const turn = p.lean * 0.6 + beat * 1.4;
    this.set("body", "transform", `rotate(${f(turn)} 0 -110) translate(0 -54) scale(1 ${f(1 + breath * 0.012)}) translate(0 54)`);
    this.set("scarf", "transform", `rotate(${f(turn)} 0 -110) translate(0 ${f(-breath * 0.8)})`);
    this.set("head", "transform",
      `translate(${f(p.headX + beat * 8)} ${f(p.headY - breath * 1.7 + bob * 4 - v * 2.5)}) rotate(${f(p.tilt + p.lean + beat * 4.5)} 0 -190)`);

    // ear fins: where the face wants them, folded under headphones, a twitch now and then
    const phones = Math.max(0, Math.min(1.05, p.headphones));
    const twitch = (at: number) => { const d = t - at; return d > 0 && d < 0.34 ? Math.sin((d / 0.34) * Math.PI) * 16 : 0; };
    const quiver = Math.max(0, p.ears) * Math.sin(t * 31) * 1.6;
    const glee = Math.max(0, p.bend - 0.7) * Math.sin(t * 9) * 5 * (this.still ? 0 : 1);
    const lag = this.still ? 0 : -this.hop.v * 0.035 - this.speed.headY * 0.03;
    const base = 14 + p.perk - phones * 62 + quiver + lag + (this.still ? 0 : breath * 1.2);
    this.set("finL", "transform", `rotate(${f(-(base + glee + twitch(this.twitchL)))})`);
    this.set("finR", "transform", `rotate(${f(-(base + p.perkR - glee + twitch(this.twitchR)))})`);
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
    for (const [side, s] of [["glintL", 1], ["glintR", p.right]] as const) {   // a spark of light in each eye
      const open = eyes > 0.8 && blink > 0.5 && h > 18 && p.pupil < 0.5;
      this.set(side, "opacity", open ? 0.9 : 0);
      if (open) this.set(side, "transform", `translate(${f(-EYE_W * 0.2 * s)} ${f(-h * s * 0.24 + p.lid * h * 0.4)})`);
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

    // his hands float where the hands of short arms would be, so every gesture of the faces still reads
    const tap = this.sway * Math.max(0, Math.sin(angle * 2)) * 7, talk = v * 9;
    const wait = i.asleep ? 0 : breath * 0.8;
    const giggle = laugh * 40;
    const rad = Math.PI / 180;
    for (const [side, a, e, m] of [["L", p.armL + wait + giggle, p.elbowL, -1], ["R", p.armR + wait + giggle + talk + tap, p.elbowR + talk, 1]] as const) {
      const b = a - e;
      const x = m * (SHOULDER.x + ARM.upper * Math.sin(a * rad) + (ARM.fore + 8) * Math.sin(b * rad));
      const drift = this.still ? 0 : Math.sin(t * 2.1 + (m > 0 ? 1.7 : 0)) * 2.5;
      const yy = SHOULDER.y + ARM.upper * Math.cos(a * rad) + (ARM.fore + 8) * Math.cos(b * rad) + drift;
      const r = this.reach.a, lean = Math.sin(t * 1.2) * 26;      // up over his head, leaning with him
      let hx = x + (m * 132 + lean - x) * r, hy = yy + (-505 + m * lean * 0.3 - yy) * r;
      if (m < 0 && this.carry) {
        const c = this.carry;
        hx += (c.x - hx) * c.w;
        hy += (c.y - hy) * c.w;
      }
      this.set("hand" + side, "transform", `translate(${f(hx)} ${f(hy)}) rotate(${f(-m * b * (1 - r) + m * 160 * r)})${m > 0 ? " scale(-1 1)" : ""}`);
      if (m < 0) {                                        // in front of him while it carries the glasses
        const front = !!this.carry && this.carry.w > 0.04;
        this.set("handL", "opacity", front ? 0 : 1);
        this.set("handC", "opacity", front ? 1 : 0);
        if (front) this.set("handC", "transform", `translate(${f(hx)} ${f(hy)}) rotate(${f(b)})`);
      }
    }

    // the glasses travel with his hand, folded small, and open as they reach his face
    // once they are off and away, the glasses stay hidden while their own fade ends
    const c = this.carry, held = !!c && !!this.specs && t - this.specs.at <= SPECS_S;
    this.set("glasses", "data-carried", held ? 1 : 0);
    this.set("specs", "opacity", c ? f(c.seen) : 1);
    this.set("specs", "transform", c ? `translate(${f(c.x)} ${f(c.y)}) rotate(${f((1 - c.size) * 40)}) scale(${f(c.size)}) translate(${-TEMPLE.x} ${-TEMPLE.y})` : "");

    // the end of his scarf swings behind his movements
    this.set("tail", "transform", `translate(30 -152) rotate(${f(this.tail.a)})`);

    this.set("headphones", "opacity", phones > 0.02 ? 1 : 0);
    this.set("headphones", "transform", `translate(0 ${f((1 - phones) * -240)})`);

    for (let n = 0; n < 3; n++) {
      const on = ((t * 2.5) % 4) > n + 0.5 || this.still;
      this.set(`dot${n}`, "r", f(Math.max(0, p.dots) * (on ? 6 : 2.5)));
      const z = this.still ? 0.3 + n * 0.25 : (t / 3.6 + n / 3) % 1;
      this.set(`z${n}`, "opacity", f(Math.max(0, p.zzz) * Math.sin(z * Math.PI)));
      this.set(`z${n}`, "transform", `translate(${f(196 + z * 56 + Math.sin(z * 7) * 6)} ${f(-400 - z * 80)}) scale(${f(0.8 + z * 0.8)})`);
      const m = this.still ? 0.35 + n * 0.2 : (t / 4.2 + n / 3) % 1, left = n === 1;
      this.set(`note${n}`, "opacity", f(this.sway * Math.sin(m * Math.PI) * 0.95));
      this.set(`note${n}`, "transform",
        `translate(${f((left ? -1 : 1) * (236 + n * 8 + m * 18) + Math.sin(m * 8 + n) * 9)} ${f(-330 - m * 150)}) rotate(${f(Math.sin(m * 6) * 12)})`);
    }
    const drip = this.still ? 0.4 : (t / 2.4) % 1;
    this.set("sweat", "opacity", f(Math.max(0, p.sweat) * Math.sin(drip * Math.PI)));
    this.set("sweat", "transform", `translate(150 ${f(-424 + drip * 50)})`);
    this.set("question", "opacity", f(Math.max(0, p.question)));
    this.set("question", "transform", `translate(200 -452) rotate(${f(8 + Math.sin(t * 2.4) * 7)}) scale(${f(Math.max(0, p.question))})`);
    if (this.still) this.sway = i.music ? 1 : 0;
  }
}
