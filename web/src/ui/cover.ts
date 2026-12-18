/**
 * The colours of a song's cover, to tint the light around Dost while it plays. If the picture
 * can't be read (no permission, no internet), there are simply no colours: nothing is made up.
 */
import { useEffect, useState } from "react";

export type Colours = [string, string, string];
const known = new Map<string, Colours | null>();

export function useCover(url: string | null): Colours | null {
  const [colours, setColours] = useState<Colours | null>(url ? known.get(url) ?? null : null);
  useEffect(() => {
    if (!url) { setColours(null); return; }
    if (known.has(url)) { setColours(known.get(url)!); return; }
    let alive = true;
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      const found = coloursOf(img);
      known.set(url, found);
      if (alive) setColours(found);
    };
    img.onerror = () => { known.set(url, null); if (alive) setColours(null); };
    img.src = url;
    return () => { alive = false; };
  }, [url]);
  return colours;
}

function coloursOf(img: HTMLImageElement): Colours | null {
  try {
    const size = 24, c = document.createElement("canvas");
    c.width = c.height = size;
    const g = c.getContext("2d", { willReadFrequently: true })!;
    g.drawImage(img, 0, 0, size, size);
    const px = g.getImageData(0, 0, size, size).data;
    const all: { r: number; g: number; b: number; s: number; l: number }[] = [];
    for (let i = 0; i < px.length; i += 4) {
      const r = px[i], gr = px[i + 1], b = px[i + 2], max = Math.max(r, gr, b), min = Math.min(r, gr, b);
      all.push({ r, g: gr, b, s: max ? (max - min) / max : 0, l: (max + min) / 510 });
    }
    const mean = (list: typeof all) => {
      const n = Math.max(1, list.length), sum = list.reduce((a, p) => ({ r: a.r + p.r, g: a.g + p.g, b: a.b + p.b }), { r: 0, g: 0, b: 0 });
      return `rgb(${Math.round(sum.r / n)} ${Math.round(sum.g / n)} ${Math.round(sum.b / n)})`;
    };
    const vivid = [...all].sort((a, b) => b.s * (0.3 + b.l) - a.s * (0.3 + a.l));
    const lit = [...all].sort((a, b) => b.l - a.l);
    return [mean(vivid.slice(0, 40)), mean(vivid.slice(40, 160)), mean(lit.slice(0, 80))];
  } catch {
    return null;                                    // the picture didn't allow reading its colours
  }
}
