import { useEffect, useRef } from "react";
import { getLive, getSpeech, useLive } from "../live/store";
import { lookFor } from "./poses";
import { Rig } from "./rig";

export const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/** Dost sitting on the edge of the desk. (0, 0) is where he sits; y goes up to about -350. */
export function Dost({ onPet }: { onPet: () => void }) {
  const root = useRef<SVGGElement>(null);
  const led = useLive((l) => l.state?.led?.join(",") ?? "0,0,0");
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
        look: lookFor(state, link), speech: on ? getSpeech() : null,
        asleep: on && state.face === "sleepy", music: on && state.face === "music", listening: on && state.face === "listening",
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
      rig = new Rig(el, input, reducedMotion());
      if (reducedMotion()) {                      // changes of expression only, no movement
        rig.step(0);
        timer = setInterval(() => rig.step(0), 200);
      } else frame = requestAnimationFrame(loop);
    };
    const follow = (e: PointerEvent) => {
      const b = el.querySelector('[data-part="face"]')!.getBoundingClientRect();
      if (!b.width) return;
      const far = (n: number) => Math.max(-1, Math.min(1, n / 420));
      rig.lookAt(far(e.clientX - b.x - b.width / 2), far(e.clientY - b.y - b.height / 2));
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
    <g ref={root} className="dost">
      <ellipse className="dost-shadow" cx="0" cy="2" rx="96" ry="9" />
      <g data-part="body">
        <path className="jacket" d="M-62 0C-70-40-62-112-34-126H34C62-112 70-40 62 0C40 10-40 10-62 0Z" />
        <path className="jacket-shade" d="M34-126C62-112 70-40 62 0C52 5 40 7 28 8C44-30 46-90 22-126Z" />
        <path className="pocket" d="M-36-6C-36-34-28-40-20-40H20C28-40 36-34 36-6" />
        <path className="collar" d="M-40-122C-24-104 24-104 40-122L34-136H-34Z" />
        <path className="string" d="M-12-110v22M12-110v18" />
        <circle className="lamp-ring" cx="0" cy="-64" r="14" />
        <circle className="chest" cx="0" cy="-64" r="9.5" style={{ fill: lit ? `rgb(${led})` : undefined }} />
        {lit && <circle className="chest-glow" cx="0" cy="-64" r="34" style={{ fill: `rgb(${led})` }} />}
      </g>

      {(["L", "R"] as const).map((side) => (       // thighs towards us, shins over the desk's edge
        <g key={side}>
          <g data-part={"leg" + side}>
            <path className="trousers" d="M0 0V44" />
            <path className="sock" d="M0 58V72" />
            <path className="shoe" transform={side === "R" ? "scale(-1 1)" : undefined} d="M-27 92c0-16 12-23 25-23h11c4 0 6 3 6 7v16z" />
          </g>
          <path className="thigh" d={side === "L" ? "M-24-14L-31 5" : "M24-14L31 5"} />
          <circle className="knee" cx={side === "L" ? -33 : 33} cy="2" r="9" />
        </g>
      ))}

      <g data-part="head">
        <g data-part="antenna">
          <path className="stalk" d="M0-334V-358" />
          <circle className="bulb" cx="0" cy="-364" r="9" />
        </g>
        {["L", "R"].map((s) => (
          <g key={s} transform={s === "R" ? "scale(-1 1)" : undefined}>
            <rect className="ear" x="-143" y="-262" width="28" height="56" rx="13" />
            <rect className="ear-light" data-part={"ear" + s} x="-143" y="-262" width="28" height="56" rx="13" opacity="0" />
          </g>
        ))}
        <rect className="shell" x="-127" y="-336" width="254" height="204" rx="84" />
        <path className="shell-shade" d="M-112-176C-90-140-58-132-43-132H43C90-132 127-164 127-216V-252C127-290 110-316 88-328C108-300 112-270 110-236C106-176 60-156 0-156C-50-156-88-160-112-176Z" />
        <path className="shine" d="M-92-300C-78-318-60-325-40-326" />
        <rect className="visor" x="-101" y="-304" width="202" height="142" rx="56" />
        <path className="visor-shine" d="M-80-262C-76-280-64-291-46-293" />
        <g transform="translate(0 -230)">
          <g data-part="cheeks" opacity="0"><ellipse cx="-70" cy="26" rx="13" ry="7" /><ellipse cx="70" cy="26" rx="13" ry="7" /></g>
          <g data-part="face" className="glow">
            <g transform="translate(-43 -10)"><path data-part="eyeL" /><circle data-part="pupilL" className="pupil" r="0" /></g>
            <g transform="translate(43 -10)"><path data-part="eyeR" /><circle data-part="pupilR" className="pupil" r="0" /></g>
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
        </g>
        <g data-part="headphones" opacity="0">
          <path className="band" d="M-134-236V-256C-134-304-106-343-46-343H46C106-343 134-304 134-256V-236" />
          {[-1, 1].map((s) => (
            <g key={s} transform={`scale(${s} 1)`}>
              <rect className="cup" x="116" y="-272" width="38" height="78" rx="17" />
              <rect className="pad" x="108" y="-264" width="18" height="62" rx="9" />
            </g>
          ))}
        </g>
      </g>

      {["L", "R"].map((s) => (
        <g key={s} transform={`translate(${s === "L" ? -52 : 52} -106)${s === "R" ? " scale(-1 1)" : ""}`}>
          <g data-part={"arm" + s}>
            <path className="sleeve" d="M0 0V46" />
            <g data-part={"elbow" + s} transform="translate(0 46)">
              <path className="sleeve" d="M0 0V30" />
              <path className="cuff" d="M-12 33H12" />
              <circle className="hand" cx="0" cy="47" r="14" />
            </g>
          </g>
        </g>
      ))}

      <g className="extras" aria-hidden="true">
        {[0, 1, 2].map((n) => <text key={n} data-part={"z" + n} className="zzz" opacity="0">z</text>)}
        {[0, 1, 2].map((n) => (
          <path key={n} data-part={"note" + n} className="note" opacity="0"
            d={n === 1 ? "M0 0a7 5.5 0 1 0 .1 0M7 4V-26L26-31V-2M19-3a7 5.5 0 1 0 .1 0" : "M0 0a7 5.5 0 1 0 .1 0M7 4V-28C10-20 18-20 16-10"} />
        ))}
        <path data-part="sweat" className="sweat" opacity="0" d="M0-14C8-3 10 1 10 6A10 10 0 0 1-10 6C-10 1-8-3 0-14Z" />
        <text data-part="question" className="question" opacity="0">?</text>
      </g>

      <rect className="pet" x="-130" y="-345" width="260" height="215" rx="90" role="button" tabIndex={0}
        aria-label="Pat Dost on the head" onClick={onPet}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onPet(); } }} />
    </g>
  );
}
