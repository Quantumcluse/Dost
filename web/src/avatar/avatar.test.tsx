import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { calm } from "../../e2e/fake";
import { Dost } from "./Dost";
import { FACES, lookFor, mouthAt, mouthPath, eyePath } from "./poses";
import { Rig, type RigInput, SPECS_S, specsAt } from "./rig";

const names = Object.keys(FACES) as (keyof typeof FACES)[];

describe("poses", () => {
  it("has one for every face the program knows", () => expect(names).toHaveLength(23));
  it("gives Saathi's faces, and only those, his glasses", () => {
    expect(names.filter((n) => FACES[n].glasses)).toEqual(
      ["saathi", "saathi_read", "saathi_think", "saathi_write", "saathi_smug", "saathi_shock"]);
  });
  it("puts the glasses on for a Saathi face", () => {
    const { container } = render(<svg><Dost onPet={() => {}} look={FACES.saathi_read} still /></svg>);
    expect(container.querySelector(".glasses")?.hasAttribute("data-on")).toBe(true);
    const plain = render(<svg><Dost onPet={() => {}} look={FACES.happy} still /></svg>);
    expect(plain.container.querySelector(".glasses")?.hasAttribute("data-on")).toBe(false);
  });
  it("shows the face on the desk, and crosses when the program is gone", () => {
    expect(lookFor({ ...calm, face: "smug" }, "on")).toBe(FACES.smug);
    expect(lookFor(calm, "lost")).toBe(FACES.offline);
    expect(lookFor(null, "starting")).toBe(FACES.neutral);
  });
  it("reads the mouth between two steps and after the end", () => {
    expect(mouthAt([0, 1, 0.5], 50, 25)).toBeCloseTo(0.5);
    expect(mouthAt([0, 1], 50, 1000)).toBe(0);
    expect(mouthAt([0, 1], 50, -10)).toBe(0);
  });
  it("draws only real numbers", () => {
    for (const n of names) expect(mouthPath(FACES[n].pose)).not.toContain("NaN");
    expect(eyePath(34, 4, 0.5, 15, 0)).not.toContain("NaN");
  });
});

describe("rig", () => {
  it("moves between all faces without a broken value, and settles", () => {
    const { container } = render(<svg><Dost onPet={() => {}} /></svg>);
    const root = container.querySelector(".dost")!;
    const input: RigInput = { look: FACES.neutral, speech: null, asleep: false, music: false, listening: false };
    const rig = new Rig(root, () => input);
    for (const from of names) for (const to of names) {
      input.look = FACES[from];
      input.music = from === "music";
      for (let i = 0; i < 6; i++) rig.step(1 / 60);
      input.look = FACES[to];
      for (let i = 0; i < 10; i++) rig.step(i ? 1 / 60 : 5);     // also after the laptop slept
      for (const e of root.querySelectorAll("[data-part]"))
        for (const a of e.attributes) {
          expect(a.value).not.toMatch(/NaN|Infinity|undefined/);
          if (a.name === "r") expect(Number(a.value)).toBeGreaterThanOrEqual(0);
        }
    }
    input.look = FACES.music;
    for (let i = 0; i < 240; i++) rig.step(1 / 60);
    expect(root.querySelector("[data-part=headphones]")!.getAttribute("opacity")).toBe("1");
  });
});

describe("putting the glasses on", () => {
  it("starts with the hand at rest and the glasses hidden in his pocket", () => {
    const s = specsAt(0);
    expect(s.w).toBe(0);
    expect(s.seen).toBe(0);
    expect(s.size).toBeLessThan(0.5);
  });
  it("ends with the glasses open on his face and the hand back at rest", () => {
    const s = specsAt(SPECS_S);
    expect(s).toMatchObject({ w: 0, seen: 1, size: 1, x: -142, y: -350 });
  });
  it("carries them up from the pocket to his face", () => {
    const ys = [0.6, 0.8, 1, 1.12].map((u) => specsAt(u).y);
    ys.slice(1).forEach((y, n) => expect(y).toBeLessThan(ys[n]));
  });
});
