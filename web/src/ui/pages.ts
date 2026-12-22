/**
 * A long line from Dost, cut into pages that fit his bubble: whole sentences where they fit,
 * at commas or whole words where a sentence is too long. While he speaks, each page shows when his voice
 * gets to it; afterwards they take turns.
 */
export const PAGE_CHARS = 95;

export function splitPages(text: string, max = PAGE_CHARS): string[] {
  const words = (s: string) => s.split(/\s+/).filter(Boolean);
  const sentences = text.trim().match(/[^.!?]+(?:[.!?]+["')\]]*|$)\s*/g)?.map((s) => s.trim()).filter(Boolean) ?? [];
  const pages: string[] = [];
  let page = "";
  const add = (piece: string) => {
    if (!page) page = piece;
    else if (page.length + 1 + piece.length <= max) page += " " + piece;
    else { pages.push(page); page = piece; }
  };
  for (const s of sentences) {
    if (s.length <= max) { add(s); continue; }
    for (const part of s.split(/(?<=[,;:])\s+/)) {   // too long for one page: at its commas, then by words
      if (part.length <= max) add(part);
      else for (const w of words(part)) add(w);
    }
  }
  if (page) pages.push(page);
  return pages.length ? pages : [text];
}

/** Which page his voice is on, by how far through the line it is. */
export function pageWhileSpeaking(pages: string[], elapsed_ms: number, duration_ms: number): number {
  if (pages.length < 2 || duration_ms <= 0) return 0;
  const total = pages.reduce((n, p) => n + p.length, 0), done = Math.max(0, elapsed_ms / duration_ms) * total;
  let start = 0;
  for (let i = 0; i < pages.length; i++) {
    start += pages[i].length;
    if (done < start) return i;
  }
  return pages.length - 1;
}

/** How long a page stays when he isn't speaking: long enough to read it. */
export const readingMs = (page: string) => Math.min(7000, Math.max(2800, page.length * 60));
