/**
 * Glass that bends what is behind it. For each piece of glass a map is drawn of how far the light
 * is bent at each point: nothing in the middle, more and more towards the rounded edge, along the
 * edge's normal, like the rim of a thick lens. The map feeds an SVG displacement filter that the
 * piece uses as its backdrop filter, together with the blur.
 *
 * Only where it works (Edge and WebView2, which Dost's window uses) and when Windows asks for
 * normal movement and transparency. Everywhere else the glass is simply frosted.
 */
import { type RefObject, useEffect } from "react";

let defs: SVGSVGElement | null = null;
let count = 0;
const NS = "http://www.w3.org/2000/svg";

function supported() {
  if (typeof CSS === "undefined" || !CSS.supports?.("backdrop-filter", "url(#a)")) return false;
  if (!/Chrome\//.test(navigator.userAgent)) return false;              // Safari and Firefox don't draw it
  return !matchMedia("(prefers-reduced-transparency: reduce)").matches;
}

/** The map: red is the push left or right, green up or down, 128 is none. */
function map(w: number, h: number, r: number, rim: number): string {
  const s = 0.5, W = Math.max(2, Math.round(w * s)), H = Math.max(2, Math.round(h * s));
  const canvas = document.createElement("canvas");
  canvas.width = W; canvas.height = H;
  const ctx = canvas.getContext("2d")!;
  const img = ctx.createImageData(W, H), d = img.data;
  const hw = w / 2, hh = h / 2, rr = Math.min(r, hw, hh);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const px = (x + 0.5) / s - hw, py = (y + 0.5) / s - hh;
    // distance to the rounded edge (negative inside) and the direction out of the glass
    const qx = Math.abs(px) - (hw - rr), qy = Math.abs(py) - (hh - rr);
    let nx: number, ny: number, dist: number;
    if (qx > 0 && qy > 0) {
      const l = Math.hypot(qx, qy) || 1;
      nx = (qx / l) * Math.sign(px); ny = (qy / l) * Math.sign(py); dist = l - rr;
    } else if (qx > qy) { nx = Math.sign(px); ny = 0; dist = qx - rr; }
    else { nx = 0; ny = Math.sign(py); dist = qy - rr; }
    const inside = -dist, k = inside < rim ? (1 - Math.max(0, inside) / rim) ** 2 : 0;
    const i = (y * W + x) * 4;
    d[i] = 128 - nx * k * 127; d[i + 1] = 128 - ny * k * 127; d[i + 2] = 128; d[i + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  return canvas.toDataURL();
}

/**
 * Makes the element bend the light at its rim. `bend` is how far, in pixels; `blur` and
 * `saturate` are the frosting. Sets --g-filter (or the variable named) on the element.
 */
export function useLiquid(ref: RefObject<HTMLElement | null>, { bend = 26, blur = 14, saturate = 1.8, rim = 22, variable = "--g-filter" } = {}) {
  useEffect(() => {
    const el = ref.current;
    if (!el || !supported()) return;
    if (!defs) {
      defs = document.createElementNS(NS, "svg");
      defs.setAttribute("aria-hidden", "true");
      defs.style.cssText = "position:absolute;width:0;height:0;overflow:hidden";
      document.body.appendChild(defs);
    }
    const id = `liquid-${++count}`;
    const filter = document.createElementNS(NS, "filter");
    filter.id = id;
    filter.setAttribute("color-interpolation-filters", "sRGB");
    const image = document.createElementNS(NS, "feImage");
    image.setAttribute("result", "map");
    image.setAttribute("preserveAspectRatio", "none");
    const move = document.createElementNS(NS, "feDisplacementMap");
    move.setAttribute("in", "SourceGraphic");
    move.setAttribute("in2", "map");
    move.setAttribute("scale", String(bend));
    move.setAttribute("xChannelSelector", "R");
    move.setAttribute("yChannelSelector", "G");
    filter.append(image, move);
    defs.appendChild(filter);

    let last = "";
    const draw = () => {
      const { width: w, height: h } = el.getBoundingClientRect();
      const r = parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0;
      const key = `${Math.round(w)}x${Math.round(h)}r${r}`;
      if (!w || !h || key === last) return;
      last = key;
      for (const [k, v] of [["x", "0"], ["y", "0"], ["width", String(w)], ["height", String(h)]]) {
        image.setAttribute(k, v);
        filter.setAttribute(k, v);
      }
      filter.setAttribute("filterUnits", "userSpaceOnUse");
      image.setAttribute("href", map(w, h, r, rim));
      el.style.setProperty(variable, `blur(${blur}px) saturate(${saturate}) url(#${id})`);
    };
    draw();
    const watch = new ResizeObserver(draw);
    watch.observe(el);
    return () => {
      watch.disconnect();
      filter.remove();
      el.style.removeProperty(variable);
    };
  }, [ref, bend, blur, saturate, rim, variable]);
}

/**
 * The pointer is a light. Glass rims catch it from its side, and the far parts of his world move
 * a little less than the near ones. Sets --mx and --my, each from -1 to 1, on the element.
 */
export function usePointerLight(ref: RefObject<HTMLElement | null>) {
  useEffect(() => {
    const el = ref.current;
    if (!el || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let frame = 0, x = 0, y = 0;
    const set = () => {
      frame = 0;
      el.style.setProperty("--mx", x.toFixed(3));
      el.style.setProperty("--my", y.toFixed(3));
      el.style.setProperty("--light-turn", `${(x * 40).toFixed(1)}deg`);
    };
    const move = (e: PointerEvent) => {
      x = (e.clientX / innerWidth) * 2 - 1;
      y = (e.clientY / innerHeight) * 2 - 1;
      if (!frame) frame = requestAnimationFrame(set);
    };
    addEventListener("pointermove", move, { passive: true });
    return () => { removeEventListener("pointermove", move); cancelAnimationFrame(frame); };
  }, [ref]);
}
