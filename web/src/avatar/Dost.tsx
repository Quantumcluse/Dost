import { useEffect, useRef } from "react";
import { getLive, getSpeech, useLive } from "../live/store";
import { getAttention } from "./attention";
import { type Look, lookFor } from "./poses";
import { ARM, Rig } from "./rig";

export const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/** The drawing's box: x from -260 to 260, y from -520 (above the antenna) to 50 (under the dock). */
export const VIEW = "-260 -520 520 570";

/**
 * Dost standing on his dock. (0, 0) is the top of the dock between his feet.
 * A big screen for a head, like the small screen of the real one, on a small body.
 */
/** His face: eyes, brows, mouth and the drawings that replace the eyes. Moved by the rig. */
export function FaceParts() {
  return (
    <>
      <g data-part="cheeks" opacity="0"><ellipse cx="-70" cy="26" rx="14" ry="8" /><ellipse cx="70" cy="26" rx="14" ry="8" /></g>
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

/** One of his faces, standing still, on a small screen. */
export function FaceIcon({ look, name }: { look: Look; name: string }) {
  const ref = useRef<SVGGElement>(null);
  useEffect(() => {
    new Rig(ref.current!, () => ({ look, speech: null, asleep: false, music: false, listening: false }), true).step(0);
  }, [look]);
  return (
    <svg className="face-icon" viewBox="-118 -86 236 172" data-face={name} aria-hidden="true">
      <rect className="mini-visor" x="-118" y="-86" width="236" height="172" rx="70" />
      <g ref={ref}><g transform="translate(0 4) scale(1.12)"><FaceParts /></g></g>
    </svg>
  );
}

export function Dost({ onPet, look, still }: { onPet: () => void; look?: Look; still?: boolean }) {
  const root = useRef<SVGGElement>(null);
  const fixed = useRef(look);
  fixed.current = look;
  const led = useLive((l) => (l.link === "on" ? l.state?.led?.join(",") ?? "0,0,0" : "0,0,0"));
  const lit = led !== "0,0,0";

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
        attend: getAttention(),
      };
    };
    const loop = (now: number) => {
      frame = requestAnimationFrame(loop);
      if (now - last < 30 && !rig.lively) return;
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

  return (
    <g ref={root} className="dost" style={lit ? ({ "--led": `rgb(${led})` } as React.CSSProperties) : undefined} data-lit={lit}>
      <defs>
        <radialGradient id="d-shell" cx=".34" cy=".22" r=".95">
          <stop offset="0" stopColor="var(--shell-hi)" /><stop offset=".55" stopColor="var(--shell)" /><stop offset="1" stopColor="var(--shell-lo)" />
        </radialGradient>
        <linearGradient id="d-visor" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="var(--visor-hi)" /><stop offset="1" stopColor="var(--visor)" />
        </linearGradient>
        <radialGradient id="d-dock" cx=".5" cy=".3" r=".7">
          <stop offset="0" stopColor="var(--dock-hi)" /><stop offset="1" stopColor="var(--dock)" />
        </radialGradient>
        <linearGradient id="d-cap" x1="0" y1="0" x2=".4" y2="1">
          <stop offset="0" stopColor="var(--iris-hi)" /><stop offset="1" stopColor="var(--iris-deep)" />
        </linearGradient>
        <clipPath id="d-head"><rect x="-152" y="-432" width="304" height="260" rx="112" /></clipPath>
        <radialGradient id="d-pool"><stop offset="0" stopColor="var(--glow)" stopOpacity=".55" /><stop offset="1" stopColor="var(--glow)" stopOpacity="0" /></radialGradient>
      </defs>

      {/* the dock: a glass puck that glows a little in his colour */}
      <ellipse className="dock-pool" cx="0" cy="6" rx="210" ry="40" fill="url(#d-pool)" />
      <ellipse className="dock-side" cx="0" cy="14" rx="168" ry="30" />
      <ellipse className="dock" cx="0" cy="4" rx="168" ry="28" fill="url(#d-dock)" />
      <ellipse className="dock-rim" cx="0" cy="4" rx="150" ry="22" />
      <ellipse className="dost-shadow" cx="0" cy="4" rx="78" ry="11" />

      {(["L", "R"] as const).map((side) => (
        <g key={side} data-part={"leg" + side} transform={`translate(${side === "L" ? -28 : 28} -46)`}>
          <path className="leg" d="M0 0V24" />
          <path className="foot" transform={side === "R" ? "scale(-1 1)" : undefined} d="M-26 44C-26 30-15 24 0 24H6C14 24 18 30 18 38V44Z" />
        </g>
      ))}

      <g data-part="body">
        <path className="torso" d="M-60-190C-68-142-66-90-52-64C-38-42 38-42 52-64C66-90 68-142 60-190Z" />
        <path className="torso-shade" d="M60-190C68-142 66-90 52-64C44-51 30-46 14-44C38-70 46-124 34-190Z" />
        <rect className="bib" x="-34" y="-146" width="68" height="62" rx="24" />
        <circle className="chest" cx="0" cy="-115" r="10" />
        <circle className="chest-glow" cx="0" cy="-115" r="26" />
        <ellipse className="neck" cx="0" cy="-184" rx="58" ry="12" />
      </g>

      {(["L", "R"] as const).map((s) => (
        <g key={s} transform={`translate(${s === "L" ? -60 : 60} -158)${s === "R" ? " scale(-1 1)" : ""}`}>
          <g data-part={"arm" + s}>
            <path className="arm-edge" d={`M0 0V${ARM.upper}`} /><path className="arm" d={`M0 0V${ARM.upper}`} />
            <g data-part={"elbow" + s} transform={`translate(0 ${ARM.upper})`}>
              <path className="arm-edge" d={`M0 0V${ARM.fore}`} /><path className="arm" d={`M0 0V${ARM.fore}`} />
              <circle className="hand" cx="0" cy={ARM.fore + 10} r="15" />
            </g>
          </g>
        </g>
      ))}

      <g data-part="head">
        <g data-part="antenna">
          {/* a curl of a cowlick; its tip is the light of the real Dost */}
          <path className="curl" d="M-6-420C-10-452 4-476 30-488C48-496 64-486 61-470C58-458 44-457 39-466" />
          <circle className="tip-glow" cx="39" cy="-467" r="22" />
          <circle className="tip" cx="39" cy="-467" r="9" />
        </g>
        {(["L", "R"] as const).map((s) => (
          <g key={s} transform={s === "R" ? "scale(-1 1)" : undefined}>
            <circle className="pod" cx="-156" cy="-292" r="34" />
            <circle className="pod-ring" cx="-158" cy="-292" r="21" />
            <circle className="pod-light" data-part={"ear" + s} cx="-158" cy="-292" r="21" opacity="0" />
          </g>
        ))}
        <rect className="shell" x="-152" y="-432" width="304" height="260" rx="112" />
        <path className="shell-shade" d="M-138-238C-118-196-80-176-40-174H40C100-174 152-212 152-270V-300C152-344 132-380 104-400C130-366 136-330 132-292C126-226 74-200 0-200C-60-200-110-210-138-238Z" />
        <path className="rim" d="M118-394C140-374 152-342 152-304V-286" />
        <path className="shine" d="M-108-376C-92-394-70-404-44-406" />
        <rect className="visor" x="-121" y="-388" width="242" height="180" rx="76" />
        <path className="visor-shine" d="M-100-318C-98-336-92-350-82-360" />
        {/* his hair: a cap of colour whose fringe falls just over the screen */}
        <g clipPath="url(#d-head)">
          <path className="cap" d="M-170-318C-162-362-140-396-110-410Q-108-390-98-372Q-78-396-38-410Q-36-386-22-362Q4-398 40-412Q40-394 52-378Q70-402 96-408C128-408 152-380 170-330L170-500H-170Z" />
          <path className="cap-shine" d="M-118-396C-100-414-72-424-38-426" />
        </g>
        <g className="screen" transform="translate(0 -300) scale(1.12)">
          <FaceParts />
        </g>
        <g data-part="headphones" opacity="0">
          <path className="band" d="M-166-300C-170-404-118-452 0-452C118-452 170-404 166-300" />
          <path className="band-inner" d="M-150-330C-146-410-100-438 0-438C100-438 146-410 150-330" />
          {[-1, 1].map((s) => (
            <g key={s} transform={`scale(${s} 1)`}>
              <rect className="cup" x="142" y="-344" width="44" height="104" rx="20" />
              <rect className="cup-light" x="174" y="-318" width="6" height="52" rx="3" />
            </g>
          ))}
        </g>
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

      <rect className="pet" x="-160" y="-440" width="320" height="272" rx="112" role="button" tabIndex={0}
        aria-label="Pat Dost on the head" onClick={onPet}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPet(); } }} />
    </g>
  );
}
