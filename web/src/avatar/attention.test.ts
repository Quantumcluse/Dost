import { describe, expect, it } from "vitest";
import { attend, getAttention } from "./attention";

describe("attention", () => {
  it("follows the newest reason that still holds", () => {
    attend("lens", { x: 1, y: 0 });
    attend("typing", { x: 0, y: 1 });
    expect(getAttention()).toEqual({ x: 0, y: 1 });
    attend("typing", null);
    expect(getAttention()).toEqual({ x: 1, y: 0 });
    attend("lens", null);
    expect(getAttention()).toBeNull();
  });
});
