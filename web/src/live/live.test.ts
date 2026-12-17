import { describe, expect, it } from "vitest";
import { calm } from "../../e2e/fake";
import { partOfDay, kindOf } from "../scene/sky";
import { runs } from "../ui/Chart";
import { ago, countdown, sensorNote, statusLine, trusted } from "../ui/format";
import { getLive, getSpeech, handle } from "./store";

describe("store", () => {
  it("starts with nothing and takes whole states", () => {
    handle("sensors", calm.sensors);                     // before the first state: ignored
    expect(getLive().state).toBeNull();
    handle("state", calm);
    expect(getLive()).toMatchObject({ link: "on", state: { face: "neutral" } });
    handle("sensors", { ...calm.sensors, dark: true });
    expect(getLive().state!.sensors.dark).toBe(true);
    expect(getLive().state!.face).toBe("neutral");
  });
  it("forgets the mouth when the speech is over, even if the end was missed", () => {
    handle("speech", { text: "hi", loudness: [1], step_ms: 50, duration_ms: 50, started_at: 0 }, 10);
    expect(getSpeech()?.at).toBe(10);
    handle("state", calm);
    expect(getSpeech()).toBeNull();
  });
  it("counts new entries", () => {
    const before = getLive().entries;
    handle("interaction", { id: 1 });
    expect(getLive().entries).toBe(before + 1);
  });
});

describe("honest values", () => {
  it("trusts only valid readings", () => {
    expect(trusted({ value: 0, status: "valid", age_s: 0 })).toBe(0);
    for (const status of ["invalid", "stale", "missing", "disconnected"] as const) {
      expect(trusted({ value: 21, status, age_s: 5 })).toBeNull();
      expect(sensorNote({ value: 21, status, age_s: 5 }, "light")).not.toBe("Live");
    }
  });
  it("stops the line at gaps", () => {
    expect(runs([null, 1, 2, null, null, 3, null])).toEqual([[[1, 1], [2, 2]], [[5, 3]]]);
    expect(runs([null])).toEqual([]);
  });
  it("says how he is", () => {
    expect(statusLine(calm, "on")).toBe("Awake on your desk");
    expect(statusLine({ ...calm, device: { ...calm.device, simulator: true } }, "on")).toContain("no real Dost");
    expect(statusLine({ ...calm, device: { ...calm.device, connected: false } }, "on")).toBe("Not plugged in");
    expect(statusLine(calm, "lost")).toContain("stopped");
  });
});

it("formats times", () => {
  expect([countdown(0.2), countdown(65), countdown(3725), countdown(-4)]).toEqual(["0:01", "1:05", "1:02:05", "0:00"]);
  expect([ago(5), ago(180), ago(7200)]).toEqual(["just now", "3 min ago", "2 h ago"]);
});

it("knows the sky", () => {
  expect([3, 6, 12, 18, 23].map(partOfDay)).toEqual(["night", "dawn", "day", "dusk", "night"]);
  expect([0, 2, 45, 61, 75, 80, 86, 95].map(kindOf)).toEqual(["clear", "clouds", "fog", "rain", "snow", "rain", "snow", "storm"]);
});
