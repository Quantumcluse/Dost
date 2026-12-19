import { useEffect, useId, useRef } from "react";
import { getLive, getSpeech, useLive } from "../live/store";
import { getAttention } from "./attention";
import { type Look, lookFor } from "./poses";
import { Rig } from "./rig";

export const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/**
 * The drawing's box. (0, 0) is the floor under him; he hovers above it. Above 0 is Dost, below it
 * his reflection in the floor of his world.
 */
export const VIEW = "-320 -560 640 760";

/** The shape of his head: wide and soft, fuller at the cheeks than at the top, like a dumpling. */
const HEAD = "M0-468C104-468 168-432 176-350C182-290 172-232 130-208C96-192 52-190 0-190C-52-190-96-192-130-208C-172-232-182-290-176-350C-168-432-104-468 0-468Z";
/** The dark glass in front of his face. */
const VISOR = "M0-436C88-436 142-406 148-342C153-288 144-250 110-232C82-219 46-217 0-217C-46-217-82-219-110-232C-144-250-153-288-148-342C-142-406-88-436 0-436Z";
/** One ear fin, pointing out to the right from where it sits on his head. */
const FIN = "M-6-24C24-34 62-30 80-14C90-4 86 12 70 17C46 24 16 26-6 22Z";

/** His face: eyes, brows, mouth and the drawings that replace the eyes. Moved by the rig. */
export function FaceParts() {
  return (
    <>
      <g data-part="cheeks" opacity="0"><ellipse cx="-74" cy="24" rx="20" ry="11" /><ellipse cx="74" cy="24" rx="20" ry="11" /></g>
      <g data-part="face" className="glow">
        <g transform="translate(-43 -10)"><path data-part="eyeL" /><circle data-part="pupilL" className="pupil" r="0" /><circle data-part="glintL" className="glint" r="4.5" opacity="0" /></g>
        <g transform="translate(43 -10)"><path data-part="eyeR" /><circle data-part="pupilR" className="pupil" r="0" /><circle data-part="glintR" className="glint" r="4.5" opacity="0" /></g>
        {["L", "R"].map((s) => (
          <g key={s}>
            <path data-part={"arch" + s} className="line" d="M-18 8C-13-14 13-14 18 8" opacity="0" />
            <path data-part={"squeeze" + s} className="line" d={s === "L" ? "M-16-12L12 0L-16 12" : "M16-12L-12 0L16 12"} opacity="0" />
            <path data-part={"heart" + s} d="M0 20C-30 0-24-20-11-20C-4-20 0-14 0-10C0-14 4-20 11-20C24-20 30 0 0 20Z" opacity="0" />
            <path data-part={"cross" + s} className="line" d="M-12-12L12 12M12-12L-12 12" opacity="0" />
            <path data-part={"brow" + s} className="line brow" d="M-17 0H17" opacity="0" />
          </g>
        ))}
        <g transform="translate(0 39)"><path data-part="mouth" className="mouth" /></g>
        {[-20, 0, 20].map((x, n) => <circle key={x} data-part={"dot" + n} cx={x} cy="39" r="0" />)}
      </g>
    </>
  );
}

/** One of his faces, standing still, on a piece of his visor. */
export function FaceIcon({ look, name }: { look: Look; name: string }) {
  const ref = useRef<SVGGElement>(null);
  useEffect(() => {
    new Rig(ref.current!, () => ({ look, speech: null, asleep: false, music: false, listening: false }), true).step(0);
  }, [look]);
  return (
    <svg className="face-icon" viewBox="-150 -110 300 220" data-face={name} aria-hidden="true">
      <path className="visor" d={VISOR} transform="translate(0 326)" />
      <g ref={ref}><g transform="translate(0 4) scale(1.25)"><FaceParts /></g></g>
    </svg>
  );
}

export function Dost({ onPet, look, still }: { onPet: () => void; look?: Look; still?: boolean }) {
  const root = useRef<SVGGElement>(null);
  const id = useId().replace(/:/g, "");
  const fixed = useRef(look);
  fixed.current = look;
  const led = useLive((l) => (l.link === "on" ? l.state?.led?.join(",") ?? "0,0,0" : "0,0,0"));
  const lit = led !== "0,0,0";
  const focusing = useLive((l) => !look && l.link === "on" && l.state?.timer?.kind === "focus");
  const studying = useLive((l) => (look ? !!look.glasses : l.link === "on" && l.state?.mode === "saathi"));

  useEffect(() => {
    const el = root.current!;
    const query = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    let frame = 0, last = performance.now(), timer: ReturnType<typeof setInterval> | undefined;
    let rig: Rig;
    const input = () => {
      const { state, link } = getLive();
      const on = link === "on" && !!state;
      return {
        look: fixed.current ?? lookFor(state, link), speech: on && !fixed.current ? getSpeech() : null,
        ...(fixed.current ? { asleep: fixed.current.pose.zzz > 0, music: fixed.current.pose.headphones > 0, listening: fixed.current.pose.ears > 0 }
          : { asleep: on && state.face === "sleepy", music: on && state.face === "music", listening: on && state.face === "listening" }),
        mode: on && !fixed.current ? state.mode : undefined,
        attend: getAttention(),
        stretching: on && !fixed.current && state.rule === "move_nudge",
        beat: on && !fixed.current ? state.beat : null,
      };
    };
    const loop = (now: number) => {
      frame = requestAnimationFrame(loop);
      if (now - last < 48 && !rig.lively) return;            // resting: 20 drawings a second are enough
      rig.step((now - last) / 1000);
      last = now;
    };
    const start = () => {
      cancelAnimationFrame(frame);
      clearInterval(timer);
      const calm = still ?? reducedMotion();
      rig = new Rig(el, input, calm);
      if (calm) {                      // changes of expression only, no movement
        rig.step(0);
        timer = setInterval(() => rig.step(0), 200);
      } else frame = requestAnimationFrame(loop);
    };
    const follow = (e: PointerEvent) => {
      const face = el.querySelector('[data-part="face"]')!.getBoundingClientRect();
      if (!face.width) return;
      const far = (n: number) => Math.max(-1, Math.min(1, n / 420));
      const head = el.querySelector(".pet")!.getBoundingClientRect();
      const over = e.clientX > head.left && e.clientX < head.right && e.clientY > head.top && e.clientY < head.bottom;
      rig.lookAt(far(e.clientX - face.x - face.width / 2), far(e.clientY - face.y - face.height / 2), over);
    };
    start();
    query?.addEventListener("change", start);
    window.addEventListener("pointermove", follow, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      clearInterval(timer);
      query?.removeEventListener("change", start);
      window.removeEventListener("pointermove", follow);
    };
  }, []);

  const fins = (["L", "R"] as const).map((s) => (
    <g key={s} transform={`translate(${s === "L" ? -168 : 168} -356)${s === "L" ? " scale(-1 1)" : ""}`}>
      <g data-part={"fin" + s}>
        <path className="fin" fill={`url(#${id}-body)`} d={FIN} />
        <path className="fin-edge" d="M8-21C34-27 60-23 74-11" />
        <path className="fin-light" data-part={"ear" + s} d="M14-6H58" opacity="0" />
      </g>
    </g>
  ));

  return (
    <g ref={root} className="dost" style={lit ? ({ "--led": `rgb(${led})` } as React.CSSProperties) : undefined} data-lit={lit}>
      <defs>
        <radialGradient id={`${id}-shell`} cx=".36" cy=".2" r=".9">
          <stop offset="0" stopColor="var(--shell-hi)" /><stop offset=".6" stopColor="var(--shell)" /><stop offset="1" stopColor="var(--shell-lo)" />
        </radialGradient>
        <radialGradient id={`${id}-body`} cx=".38" cy=".25" r=".85">
          <stop offset="0" stopColor="var(--shell-hi)" /><stop offset=".65" stopColor="var(--shell)" /><stop offset="1" stopColor="var(--shell-lo)" />
        </radialGradient>
        <linearGradient id={`${id}-visor`} x1=".2" y1="0" x2=".5" y2="1">
          <stop offset="0" stopColor="var(--visor-hi)" /><stop offset=".55" stopColor="var(--visor)" /><stop offset="1" stopColor="var(--visor-lo)" />
        </linearGradient>
        <linearGradient id={`${id}-sheen`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity=".34" /><stop offset=".45" stopColor="#fff" stopOpacity=".05" /><stop offset=".46" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <mask id={`${id}-mirror`} maskUnits="userSpaceOnUse" x="-320" y="0" width="640" height="220">
          <rect x="-320" y="0" width="640" height="220" fill={`url(#${id}-fadev)`} />
        </mask>
        <linearGradient id={`${id}-fadev`} gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="200">
          <stop offset="0" stopColor="#fff" stopOpacity=".55" /><stop offset=".7" stopColor="#fff" stopOpacity="0" />
        </linearGradient>
        <radialGradient id={`${id}-shade`}><stop offset="0" stopColor="#0c1430" stopOpacity=".34" /><stop offset=".55" stopColor="#0c1430" stopOpacity=".2" /><stop offset="1" stopColor="#0c1430" stopOpacity="0" /></radialGradient>
        <radialGradient id={`${id}-hover`}><stop offset="0" stopColor="var(--glow)" stopOpacity=".55" /><stop offset="1" stopColor="var(--glow)" stopOpacity="0" /></radialGradient>
        <pattern id={`${id}-knit`} width="14" height="12" patternUnits="userSpaceOnUse">
          <path d="M0 0L7 6L14 0M0 6L7 12L14 6" className="knit" />
        </pattern>
        <clipPath id={`${id}-visor-clip`}><path d={VISOR} /></clipPath>
        <radialGradient id={`${id}-bloom`}><stop offset="0" stopColor="var(--face, var(--glow))" stopOpacity=".16" /><stop offset="1" stopColor="var(--face, var(--glow))" stopOpacity="0" /></radialGradient>
      </defs>

      {/* his reflection in the glossy floor: the same drawing, upside down, fading */}
      <g className="mirror" mask={`url(#${id}-mirror)`}><use href={`#${id}-me`} transform="scale(1 -1)" /></g>
      <ellipse data-part="shadow" className="dost-shadow" cx="0" cy="0" rx="100" ry="15" fill={`url(#${id}-shade)`} />

      <g data-part="float" id={`${id}-me`}>
        <ellipse className="hover-glow" cx="0" cy="-44" rx="70" ry="16" fill={`url(#${id}-hover)`} />

        {/* the hand furthest from you is drawn first, so the body can hide it */}
        <g data-part="handL" className="hand-wrap"><Mitten /></g>

        <g data-part="body">
          <path className="torso" fill={`url(#${id}-body)`} d="M-44-170C-58-142-64-98-60-76C-56-59-38-54 0-54C38-54 56-59 60-76C64-98 58-142 44-170Z" />
          <path className="torso-shade" d="M60-76C56-59 38-54 0-54C-24-54-40-56-50-62C-30-60 24-60 42-70C56-80 60-110 54-150C60-124 64-94 60-76Z" />
          <circle className="core-glow" cx="0" cy="-104" r="26" />
          <circle className="core-ring" cx="0" cy="-104" r="15" />
          <circle className="core" cx="0" cy="-104" r="9.5" />
          {/* the pocket his glasses live in */}
          <path className="pocket" d="M-56-94H-28C-28-80-31-71-42-71C-53-71-56-80-56-94Z" />
          <path className="pocket-stitch" d="M-53-89H-31" />
        </g>

        <g data-part="scarf">
          <path className="scarf" d="M-60-182C-30-170 30-170 60-182C66-174 66-160 58-150C30-140-30-140-58-150C-66-160-66-174-60-182Z" />
          <path className="scarf" fill={`url(#${id}-knit)`} opacity=".5" d="M-60-182C-30-170 30-170 60-182C66-174 66-160 58-150C30-140-30-140-58-150C-66-160-66-174-60-182Z" />
          <path className="scarf-fold" d="M-56-156C-28-148 28-148 56-156" />
          <g data-part="tail" transform="translate(30 -152)">
            <path className="scarf tail" d="M-12 0C-16 22-14 50-8 72L18 68C14 46 14 20 14 0Z" />
            <path className="scarf-stripe" d="M-13 40L15 38M-10 54L16 52" />
            <path className="fringe" d="M-6 72V82M2 71V82M10 70V80M16 68V77" />
          </g>
          <circle className="knot" cx="30" cy="-154" r="12" />
        </g>

        <g data-part="head">
          {fins}
          <path className="shell" fill={`url(#${id}-shell)`} d={HEAD} />
          <path className="shell-shade" d="M176-350C182-290 172-232 130-208C96-192 52-190 0-190C-52-190-96-192-130-208C-150-219-163-236-170-256C-150-222-104-206-40-204H40C110-206 160-236 170-300C174-320 175-336 176-350Z" />
          <path className="shell-shine" d="M-118-432C-90-454-50-462-6-462" />
          <path className="seam" d={VISOR} transform="translate(0 -326) scale(1.075) translate(0 326)" />
          <path className="visor" fill={`url(#${id}-visor)`} d={VISOR} />
          <g clipPath={`url(#${id}-visor-clip)`}>
            <path className="visor-sheen" fill={`url(#${id}-sheen)`} d="M-160-450H40L-160-210Z" />
            <ellipse className="visor-bloom" fill={`url(#${id}-bloom)`} cx="0" cy="-316" rx="150" ry="100" />
          </g>
          <path className="visor-rim" d="M-104-418C-70-432-34-436 0-436C34-436 70-432 104-418" />
          <g className="screen" transform="translate(0 -322) scale(1.3)">
            <FaceParts />
          </g>
          <g data-part="specs">
            <g data-part="glasses" className="glasses" data-on={focusing || studying || undefined} aria-hidden="true">
              <g className="glasses-in">
                {[-1, 1].map((s) => <rect key={s} className="lens" x={s * 56 - 42} y="-370" width="84" height="66" rx="24" />)}
                <path className="frame-bridge" d="M-16-344C-8-354 8-354 16-344" />
                <path className="frame-arm" d="M-98-350H-142M98-350H142" />
              </g>
            </g>
          </g>
          <g data-part="headphones" opacity="0">
            <path className="band" d="M-178-318C-188-446-104-506 0-506C104-506 188-446 178-318" />
            <path className="band-pad" d="M-72-492C-46-500-22-502 0-502C22-502 46-500 72-492" />
            {[-1, 1].map((s) => (
              <g key={s} transform={`scale(${s} 1)`}>
                <rect className="cup" x="160" y="-392" width="48" height="104" rx="22" />
                <rect className="cup-light" x="196" y="-366" width="6" height="52" rx="3" />
              </g>
            ))}
          </g>
          <path className="pet" d={HEAD} role="button" tabIndex={0}
            aria-label="Pat Dost on the head" onClick={onPet}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPet(); } }} />
        </g>

        <g data-part="handR" className="hand-wrap"><Mitten /></g>
        {/* his left hand again, in front of him, while it carries his glasses */}
        <g data-part="handC" className="hand-wrap" opacity="0"><Mitten /></g>
      </g>

      <g className="extras" aria-hidden="true">
        {[0, 1, 2].map((n) => <text key={n} data-part={"z" + n} className="zzz" opacity="0">z</text>)}
        {[0, 1, 2].map((n) => (
          <path key={n} data-part={"note" + n} className="note" opacity="0"
            d={n === 1 ? "M0 0a7 5.5 0 1 0 .1 0M7 4V-26L26-31V-2M19-3a7 5.5 0 1 0 .1 0" : "M0 0a7 5.5 0 1 0 .1 0M7 4V-28C10-20 18-20 16-10"} />
        ))}
        <path data-part="sweat" className="sweat" opacity="0" d="M0-14C8-3 10 1 10 6A10 10 0 0 1-10 6C-10 1-8-3 0-14Z" />
        <text data-part="question" className="question" opacity="0">?</text>
      </g>
    </g>
  );
}

/** A round mitten of a hand. Drawn pointing down; the rig turns it along his invisible arm. */
function Mitten() {
  return (
    <>
      <ellipse className="hand thumb" cx="-15" cy="-4" rx="8.5" ry="11" transform="rotate(-28 -15 -4)" />
      <ellipse className="hand" cx="0" cy="4" rx="20" ry="22" />
      <path className="hand-shine" d="M-9-9C-5-14 2-15 7-14" />
    </>
  );
}
