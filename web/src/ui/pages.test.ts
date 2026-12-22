import { describe, expect, it } from "vitest";
import { PAGE_CHARS, pageWhileSpeaking, splitPages } from "./pages";

const LONG = "You have 5 deadlines. Data Structures report due tomorrow, then the Calculus quiz on Friday. "
  + "And 2 more on my screen. Bold strategy, leaving it all for the weekend.";

describe("pages of a long line", () => {
  it("keeps a short line whole", () => expect(splitPages("Saathi online.")).toEqual(["Saathi online."]));
  it("cuts a long line at sentences, every page fitting", () => {
    const pages = splitPages(LONG);
    expect(pages.length).toBeGreaterThan(1);
    pages.forEach((p) => expect(p.length).toBeLessThanOrEqual(PAGE_CHARS));
    expect(pages.join(" ")).toBe(LONG);
  });
  it("cuts a sentence too long for a page at words", () => {
    const pages = splitPages("word ".repeat(60).trim(), 40);
    pages.forEach((p) => expect(p.length).toBeLessThanOrEqual(40));
    expect(pages.join(" ").split(" ")).toHaveLength(60);
  });
  it("follows his voice through the pages", () => {
    const pages = splitPages(LONG);
    expect(pageWhileSpeaking(pages, 0, 8000)).toBe(0);
    expect(pageWhileSpeaking(pages, 7990, 8000)).toBe(pages.length - 1);
    expect(pageWhileSpeaking(pages, 20000, 8000)).toBe(pages.length - 1);
  });
});
