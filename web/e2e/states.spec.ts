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

test("music: headphones, the cover in the dock, and the song's place", async ({ page }) => {
  await openWith(page, playing, "#music");
  await expect(page.locator("[data-part=headphones]")).toHaveAttribute("opacity", "1");
  await expect(page.locator(".pane .record")).toHaveAttribute("data-playing", "true");
  await expect(page.locator(".pane .track")).toHaveText("Blinding Lights");
  await expect(page.getByRole("button", { name: "Pause" })).toBeEnabled();
  await expect(page.getByRole("progressbar", { name: "Position in the song" })).toHaveAttribute("aria-valuetext", /of 3:20$/);
  await expect(page.locator("[data-opens=music]")).toHaveAttribute("aria-label", "Music: Blinding Lights by The Weeknd");
  await expect(page.locator(".bubble"), "the song's name is on the sticker, not in a bubble").toHaveCount(0);
  await shot(page, "music");
  await show(page, { ...calm });
  await expect(page.locator("[data-part=headphones]")).toHaveAttribute("opacity", "0");
});

test("a dark room turns his world to night", async ({ page }) => {
  await openWith(page, { face: "sleepy", asleep: true, text: "gonna take a nap...", sensors: { ...calm.sensors, light: { value: 90, status: "valid", age_s: 0 }, dark: true } });
  await expect(page.locator(".app")).toHaveAttribute("data-light", "dark");
  await expect(page.locator(".app")).toHaveAttribute("data-tone", "deep");
  await expect(page.getByRole("status")).toHaveText("Asleep");
  await shot(page, "dark");
});

test("a broken thermometer is never shown as a temperature", async ({ page }) => {
  const bad = { value: null, status: "invalid" as const, age_s: null };
  await openWith(page, { sensors: { ...calm.sensors, temp: bad, hum: bad } }, "#room");
  await expect(page.locator("[data-opens=room]")).toHaveAttribute("aria-label", "Room: check the temperature sensor");
  await expect(page.locator("[data-opens=room] .item-number")).toHaveCount(0);
  await expect(page.locator(".readings")).toContainText("Check sensor");
  await expect(page.locator(".readings")).toContainText("Bright");
  await expect(page.locator(".pane .says")).toContainText("won't guess the temperature");
  await shot(page, "broken");
});

test("unplugged, old firmware and a stopped program are explained", async ({ page }) => {
  await openWith(page, { connected: false, device: { ...calm.device, connected: false, port: null, firmware: null }, sensors: { temp: { value: null, status: "disconnected", age_s: 9 }, hum: { value: null, status: "disconnected", age_s: 9 }, light: { value: null, status: "disconnected", age_s: 9 }, dark: null } }, "#device");
  await expect(page.getByRole("status")).toHaveText("Not plugged in");
  await expect(page.locator(".pane")).toContainText("No Dost found");
  await expect(page.getByRole("button", { name: /laptop's microphone/ })).toBeEnabled();
  await show(page, { device: { ...calm.device, firmware: null, proto: 1 } });
  await expect(page.locator(".pane .notice")).toContainText("older than this window");
  await lose(page);
  await expect(page.locator(".bubble")).toContainText("has stopped");
  await expect(page.getByLabel("Say something to Dost")).toBeDisabled();
  await expect(page.locator(".pane")).not.toContainText("COM3");      // nothing old shown as live
  await expect(page.locator("[data-opens=room] .item-number")).toHaveCount(0);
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

test("listening counts down and spreads rings; a focus session shows its time and quiets his world", async ({ page }) => {
  await openWith(page, { face: "listening", activity: "listening", listen_until: Date.now() / 1000 + 3, timer: { kind: "focus", total_s: 1500, ends_at: Date.now() / 1000 + 1499 } });
  await expect(page.locator(".hearing")).toContainText(/Speak now, [23] s left/);
  await expect(page.locator(".ripple")).toHaveCount(3);
  await expect(page.getByRole("timer")).toContainText(/24:5\d/);
  await expect(page.locator("[data-opens=time]")).toHaveAttribute("aria-label", /^Focus: 24:5\d left$/);
  await expect(page.locator(".ring-left")).toHaveCount(1);
  await expect(page.locator(".app")).toHaveAttribute("data-focus", "true");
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

test("the song is a sticker above him with its cover, and its colours tint his world", async ({ page }) => {
  const cover = "data:image/svg+xml," + encodeURIComponent("<svg xmlns='http://www.w3.org/2000/svg' width='40' height='40'><rect width='40' height='40' fill='#e0245e'/></svg>");
  await openWith(page, { ...playing, music: { ...playing.music!, image: cover } });
  await expect(page.locator(".app")).toHaveAttribute("data-cover", "");
  const sticker = page.getByRole("button", { name: "Now playing: Blinding Lights by The Weeknd. Open Music" });
  await expect(sticker.locator(".np-art")).toHaveAttribute("src", cover);
  await expect(sticker).toContainText("Blinding Lights");
  await expect(sticker).toContainText("The Weeknd");
  const [s, face] = [(await sticker.boundingBox())!, (await page.locator(".figure .visor").boundingBox())!];
  expect(s.y + s.height, "above his face").toBeLessThan(face.y);
  await sticker.click();
  await expect(page.getByRole("heading", { level: 2 })).toHaveText("Music");
  await expect(sticker).toHaveCSS("opacity", "0");                      // the pane says the same
  await show(page, calm);
  await expect(page.locator(".app")).not.toHaveAttribute("data-cover", "");
  await expect(page.locator(".now-playing")).toHaveCount(0);
});

test("a day coming up and rain outside take turns above him", async ({ page }) => {
  const day = new Date(Date.now() + 3 * 86400_000), iso = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
  const soon = { id: 1, label: "maths exam", day: iso, days: 3, yearly: false, kind: "event" as const };
  const rain = { place: "Islamabad", temp: 13.6, code: 63, desc: "Rain", time: "x", cached: false, age_min: 0 };
  await page.clock.install();
  await openWith(page, { soon });
  const exam = page.getByRole("button", { name: "Maths exam: in 3 days. Open Memory" });
  await expect(exam).toContainText(String(day.getDate()));
  await exam.click();
  await expect(page.getByRole("radio", { name: "About you" })).toBeChecked();
  await page.keyboard.press("Escape");
  await show(page, { soon, outside: rain });
  await expect(exam).toBeVisible();
  await page.clock.runFor(9500);
  await expect(page.getByRole("button", { name: "Raining in Islamabad, 14°. Open Room" })).toBeVisible();
  await show(page, { ...playing, soon, outside: rain });                // a song comes first
  await expect(page.locator(".sticker")).toHaveCount(1);
  await expect(page.locator(".now-playing")).toBeVisible();
});

test("the glass bends the light at its rim in Edge", async ({ page }) => {
  await openWith(page, {}, "#memory");
  await expect.poll(() => page.locator(".pane").evaluate((e) => getComputedStyle(e).backdropFilter)).toMatch(/url\("#liquid-\d+"\)/);
  await expect.poll(() => page.locator(".talk").evaluate((e) => getComputedStyle(e).backdropFilter)).toMatch(/url\("#liquid-\d+"\)/);
});

type Box = { x: number; y: number; width: number; height: number };
const inside = (b: Box, width: number, height: number, what: string) => {
  expect(b.x, what).toBeGreaterThanOrEqual(0);
  expect(b.y, what).toBeGreaterThanOrEqual(0);
  expect(b.x + b.width, what).toBeLessThanOrEqual(width);
  expect(b.y + b.height, what).toBeLessThanOrEqual(height);
};
const apart = (a: Box, b: Box) => a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;
const box = async (page: Page, s: string) => (await page.locator(s).first().boundingBox())!;

for (const [width, height] of [[1920, 1080], [1280, 800], [1024, 640], [900, 700], [800, 900], [420, 800]])
  test(`nothing is cut off or overlapping at ${width} x ${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openWith(page, { ...playing, text: "A fairly long sentence that Dost might say about the weather, because weather is never simple." });
    await page.waitForTimeout(800);
    await shot(page, `size_${width}`);
    for (const s of [".bubble", ".talk", ".pet", ".brand", ".system", ".dock"]) inside(await box(page, s), width, height, s);
    const [bubble, head, face, brand, system, dock] = await Promise.all([".bubble", ".pet", ".figure .visor", ".brand", ".system", ".dock"].map((s) => box(page, s)));
    expect(apart(bubble, brand) && apart(bubble, system), "the bubble keeps clear of the top").toBe(true);
    expect(apart(bubble, face), "the bubble keeps clear of his face").toBe(true);
    expect(apart(dock, head), "the dock keeps clear of his head").toBe(true);
    expect(apart(system, head) && apart(brand, head), "the top keeps clear of his head").toBe(true);
    const sticker = page.locator(".sticker");                         // the song, when there is room for it
    if (await sticker.isVisible()) {
      const s = (await sticker.boundingBox())!;
      inside(s, width, height, ".sticker");
      expect(apart(s, bubble) && apart(s, brand) && apart(s, system) && apart(s, face), "the song keeps clear of his words, the top and his face").toBe(true);
    } else expect(width, "the song only gives way on small windows").toBeLessThanOrEqual(860);
  });

test("an open pane never covers him", async ({ page }) => {
  for (const [width, height] of [[1280, 800], [1024, 640], [900, 700], [420, 800]]) {
    await page.setViewportSize({ width, height });
    for (const hash of ["#room", "#memory", "#settings"]) {
      await openWith(page, {}, hash);
      await page.waitForTimeout(1100);
      const pane = await box(page, ".pane"), head = await box(page, ".pet"), dock = await box(page, ".dock");
      expect(apart(pane, head), `${hash} at ${width}: his head`).toBe(true);
      expect(apart(pane, dock), `${hash} at ${width}: the dock`).toBe(true);
      inside(pane, width, height, `pane ${hash} at ${width}`);
    }
  }
});

test("a long answer goes a page at a time with his voice, clear of the top", async ({ page }) => {
  const text = "You have 7 deadlines. Data Structures report due tomorrow, then the Calculus quiz on Friday, "
    + "and the Physics lab on Monday. And 4 more on my screen. Bold strategy, leaving it all for the weekend. "
    + "Want me to plan your study time?";
  for (const [width, height] of [[1280, 800], [1024, 640]]) {
    await page.setViewportSize({ width, height });
    const speech = { text, duration_ms: 6000, started_at: Date.now() / 1000 };
    await openWith(page, { face: "saathi_shock", mode: "saathi", speech, text: "1/7 DS report tmrw" });
    await send(page, "speech", { ...speech, loudness: [], step_ms: 50 });
    await expect(page.locator(".bubble-page")).toHaveText(/^1\/\d$/);
    const [bubble, system, brand] = await Promise.all([".bubble", ".system", ".brand"].map((s) => box(page, s)));
    expect(apart(bubble, system) && apart(bubble, brand), `the bubble keeps clear of the top at ${width}`).toBe(true);
    await expect(page.locator(".bubble-page")).toHaveText(/^2\//, { timeout: 5000 });     // his voice moves on, so does the page
    const next = await box(page, ".bubble");
    expect(apart(next, system) && apart(next, brand), `the next page too at ${width}`).toBe(true);
    await shot(page, `long_${width}_2`);
  }
});

test("in study mode the ideas over the talk line are Saathi's own", async ({ page }) => {
  await openWith(page, {});
  await page.getByLabel("Say something to Dost").focus();
  await expect(page.locator(".idea", { hasText: "What's the weather?" })).toBeVisible();
  await show(page, { mode: "saathi", face: "saathi" });
  await expect(page.locator(".idea", { hasText: "What are my deadlines?" })).toBeVisible();
  await expect(page.locator(".idea", { hasText: "What's the weather?" })).toHaveCount(0);
  await expect(page.getByPlaceholder("Ask Saathi…")).toBeVisible();
});
