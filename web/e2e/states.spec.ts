// Situations that are hard to produce on purpose, sent to the page as the program would.
import { expect, type Page, test } from "@playwright/test";
import { calm, lose, openWith, playing, send, show } from "./fake";

const shots = process.env.DOST_SHOTS;
const shot = async (page: Page, name: string) => {
  if (shots) { await page.waitForTimeout(1600); await page.screenshot({ path: `${shots}/${name}.png` }); }
};

test.beforeEach(async ({ page }) => {
  page.on("pageerror", (e) => { throw e; });
  page.on("console", (m) => { if (m.type() === "error" && /attribute|React/.test(m.text())) throw new Error(m.text()); });
});

test("music: headphones, notes, the turning record, and the song's place", async ({ page }) => {
  await openWith(page, playing, "#music");
  await expect(page.locator("[data-part=headphones]")).toHaveAttribute("opacity", "1");
  await expect(page.locator(".lens .record")).toHaveAttribute("data-playing", "true");
  await expect(page.locator(".lens .track")).toHaveText("Blinding Lights");
  await expect(page.getByRole("button", { name: "Pause" })).toBeEnabled();
  await expect(page.locator(".progress")).toContainText("3:20");
  await shot(page, "music");
  await show(page, { ...calm });
  await expect(page.locator("[data-part=headphones]")).toHaveAttribute("opacity", "0");
});

test("a dark room turns the light around him to night", async ({ page }) => {
  await openWith(page, { face: "sleepy", asleep: true, text: "gonna take a nap...", sensors: { ...calm.sensors, light: { value: 90, status: "valid", age_s: 0 }, dark: true } });
  await expect(page.locator(".app")).toHaveAttribute("data-light", "dark");
  await expect(page.locator(".app")).toHaveAttribute("data-tone", "deep");
  await expect(page.getByRole("status")).toHaveText("Asleep");
  await shot(page, "dark");
});

test("a broken thermometer is never shown as a temperature", async ({ page }) => {
  const bad = { value: null, status: "invalid" as const, age_s: null };
  await openWith(page, { sensors: { ...calm.sensors, temp: bad, hum: bad } }, "#room");
  const orb = page.locator("[data-sat=room] .orb");
  await expect(orb).toContainText("Check sensor");
  await expect(page.locator("[data-sat=room] .orb-number")).toHaveCount(0);
  await expect(page.locator(".readings")).toContainText("Check sensor");
  await expect(page.locator(".readings")).toContainText("Bright");
  await shot(page, "broken");
});

test("unplugged, old firmware and a stopped program are explained", async ({ page }) => {
  await openWith(page, { connected: false, device: { ...calm.device, connected: false, port: null, firmware: null }, sensors: { temp: { value: null, status: "disconnected", age_s: 9 }, hum: { value: null, status: "disconnected", age_s: 9 }, light: { value: null, status: "disconnected", age_s: 9 }, dark: null } }, "#device");
  await expect(page.getByRole("status")).toHaveText("Not plugged in");
  await expect(page.locator(".lens")).toContainText("No Dost found");
  await expect(page.getByRole("button", { name: /laptop's microphone/ })).toBeEnabled();
  await show(page, { device: { ...calm.device, firmware: null, proto: 1 } });
  await expect(page.locator(".lens .notice")).toContainText("older than this window");
  await lose(page);
  await expect(page.locator(".bubble")).toContainText("has stopped");
  await expect(page.getByLabel("Say something to Dost")).toBeDisabled();
  await expect(page.locator(".lens")).not.toContainText("COM3");      // nothing old shown as live
  await expect(page.locator("[data-sat=room] .orb-number")).toHaveCount(0);
  await shot(page, "lost");
  await show(page, calm);
  await expect(page.locator(".bubble")).toHaveCount(0);
});

test("the mouth follows the voice and shuts afterwards", async ({ page }) => {
  const text = "12 times 7 is 84.", height = () => page.locator("[data-part=mouth]").first().evaluate((e) => (e as SVGPathElement).getBBox().height);
  await openWith(page, {});
  await page.waitForTimeout(500);
  const shut = await height();
  await send(page, "speech", { text, duration_ms: 3000, started_at: Date.now() / 1000, loudness: Array(60).fill(1), step_ms: 50 });
  await show(page, { activity: "speaking", text: "12 x 7 = 84", speech: { text, duration_ms: 3000, started_at: Date.now() / 1000 } });
  await expect(page.locator(".bubble")).toHaveText(text);
  await expect.poll(height).toBeGreaterThan(shut + 12);
  await expect(page.getByRole("button", { name: "Stop talking" })).toBeVisible();
  await show(page, {});
  await expect.poll(height).toBeLessThan(shut + 4);
});

test("listening counts down, and a timer shows the time left on its satellite", async ({ page }) => {
  await openWith(page, { face: "listening", activity: "listening", listen_until: Date.now() / 1000 + 3, timer: { kind: "focus", total_s: 1500, ends_at: Date.now() / 1000 + 1499 } });
  await expect(page.locator(".hearing")).toContainText(/Speak now, [23] s left/);
  await expect(page.getByRole("timer")).toContainText(/24:5\d/);
  await expect(page.locator("[data-sat=time]")).toHaveAttribute("aria-label", /^Focus: 24:5\d left/);
  await shot(page, "listening");
});

test("stands still when Windows asks for less movement", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await openWith(page, { face: "smug" });
  await page.waitForTimeout(500);
  const pose = () => page.locator("[data-part=head]").getAttribute("transform");
  const first = await pose();
  await page.waitForTimeout(900);
  expect(await pose()).toBe(first);
  await expect(page.locator("[data-part=browR]").first()).toHaveAttribute("opacity", "1.00");
});

test("the song's colours tint the light while it plays, when its cover can be read", async ({ page }) => {
  const cover = "data:image/svg+xml," + encodeURIComponent("<svg xmlns='http://www.w3.org/2000/svg' width='40' height='40'><rect width='40' height='40' fill='#e0245e'/></svg>");
  await openWith(page, { ...playing, music: { ...playing.music!, image: cover } });
  await expect(page.locator(".app")).toHaveAttribute("data-cover", "");
  await show(page, calm);
  await expect(page.locator(".app")).not.toHaveAttribute("data-cover", "");
});

const inside = (b: { x: number; y: number; width: number; height: number }, width: number, height: number, what: string) => {
  expect(b.x, what).toBeGreaterThanOrEqual(0);
  expect(b.y, what).toBeGreaterThanOrEqual(0);
  expect(b.x + b.width, what).toBeLessThanOrEqual(width);
  expect(b.y + b.height, what).toBeLessThanOrEqual(height);
};
const apart = (a: { x: number; y: number; width: number; height: number }, b: typeof a) =>
  a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;

for (const [width, height] of [[1920, 1080], [1280, 800], [1024, 640], [800, 900], [420, 800]])
  test(`nothing is cut off or overlapping at ${width} x ${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openWith(page, { text: "A fairly long sentence that Dost might say about the weather, because weather is never simple." });
    await page.waitForTimeout(800);
    await shot(page, `size_${width}`);
    for (const s of [".bubble", ".talk", "[data-part=face]", ".corner", ".tools"]) inside((await page.locator(s).first().boundingBox())!, width, height, s);
    const bubble = (await page.locator(".bubble").boundingBox())!, face = (await page.locator("[data-part=face]").first().boundingBox())!;
    const corner = (await page.locator(".corner").boundingBox())!, tools = (await page.locator(".tools").boundingBox())!;
    expect(bubble.y + bubble.height).toBeLessThan(face.y);
    expect(apart(bubble, corner) && apart(bubble, tools), "the bubble keeps clear of the top").toBe(true);
    const orbs = await Promise.all((await page.locator(".sat").all()).map((o) => o.boundingBox()));
    if (width > 900) {
      orbs.forEach((o, i) => inside(o!, width, height, `satellite ${i}`));
      for (let i = 0; i < orbs.length; i++) for (let j = i + 1; j < orbs.length; j++) expect(apart(orbs[i]!, orbs[j]!), `satellites ${i} and ${j}`).toBe(true);
      const head = (await page.locator(".pet").boundingBox())!;
      orbs.forEach((o, i) => expect(apart(o!, head), `satellite ${i} and his head`).toBe(true));
    }
  });

test("an open lens never covers him", async ({ page }) => {
  for (const [width, height] of [[1280, 800], [1024, 640], [420, 800]]) {
    await page.setViewportSize({ width, height });
    for (const hash of ["#room", "#settings"]) {
      await openWith(page, {}, hash);
      await page.waitForTimeout(700);
      const lens = (await page.locator(".lens").boundingBox())!, head = (await page.locator(".pet").boundingBox())!;
      expect(apart(lens, head), `${hash} at ${width}`).toBe(true);
      inside(lens, width, height, `lens ${hash} at ${width}`);
    }
  }
});
