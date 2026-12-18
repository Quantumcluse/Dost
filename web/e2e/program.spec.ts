// The page and the real program together, with the simulated Dost.
import { expect, type Page, test } from "@playwright/test";

const state = async (page: Page) => (await page.request.get("/state")).json();
const heading = (page: Page) => page.getByRole("heading", { level: 2 });

test("a typed question is answered on both bodies and remembered", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Say something to Dost").fill("what is 12 times 7");
  await page.keyboard.press("Enter");
  await expect(page.locator(".bubble")).toContainText("84");
  expect((await state(page)).face).toBe("happy");
  await page.getByRole("button", { name: /^Memory/ }).click();
  await page.getByRole("radio", { name: "Talks" }).check();
  await expect(page.locator(".entry").first()).toContainText("what is 12 times 7");
});

test("typing anywhere talks to him", async ({ page }) => {
  await page.goto("/");
  await page.locator("body").click({ position: { x: 30, y: 300 } });
  await page.keyboard.type("hello");
  await expect(page.getByLabel("Say something to Dost")).toBeFocused();
  await expect(page.getByLabel("Say something to Dost")).toHaveValue("hello");
});

test("every pane opens from the dock or the top with the keyboard, and closes with Escape", async ({ page }) => {
  await page.goto("/");
  for (const [name, title] of [[/^Room/, "Room"], [/^Focus/, "Focus and timers"], [/^Music/, "Music"], [/^Memory/, "Memory"], [/^Device/, "Device"], [/^Settings$/, "Settings"], [/^Help$/, "Help"]] as const) {
    const opener = page.getByRole("button", { name }).first();
    await opener.focus();
    await page.keyboard.press("Enter");
    await expect(heading(page)).toHaveText(title);
    await expect(heading(page)).toBeFocused();
    await expect(opener).toHaveAttribute("aria-expanded", "true");
    await expect(page.locator(".pane .problem")).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(page.locator(".pane")).toHaveCount(0);
    await expect(opener).toBeFocused();
  }
});

test("the dock goes from one pane to the next, he steps aside, and Back goes back", async ({ page }) => {
  await page.goto("/#room");
  await expect(heading(page)).toHaveText("Room");
  await expect(page.locator(".app")).toHaveAttribute("data-side", "left");
  await page.getByRole("button", { name: /^Memory/ }).click();
  await expect(heading(page)).toHaveText("Memory");
  await expect(page.locator(".app")).toHaveAttribute("data-side", "right");
  await page.goBack();
  await expect(heading(page)).toHaveText("Room");
  for (const [old, title] of [["#talk", "Memory"], ["#journal", "Memory"], ["#timer", "Focus and timers"]]) {
    await page.goto(`/${old}`);
    await expect(heading(page)).toHaveText(title);                 // the old addresses still work
  }
});

test("patting his head makes him happy", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Pat Dost on the head" }).press("Enter");
  await expect.poll(async () => (await state(page)).face).toBe("love");
  await expect(page.locator(".figure [data-part=heartL]")).toHaveAttribute("opacity", "1");
});

test("a face by hand, sleep and waking up", async ({ page }) => {
  await page.goto("/#device");
  await page.getByRole("button", { name: "Smug" }).click();
  await expect(page.getByRole("button", { name: "Smug" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Back to normal" }).click();
  await page.getByRole("button", { name: "Send him to sleep" }).click();
  await expect(page.getByRole("status")).toHaveText("Asleep");
  await page.getByRole("button", { name: "Wake him up" }).click();
  await expect(page.getByRole("status")).not.toHaveText("Asleep");
});

test("a timer by words, shown at his feet, stopped by hand", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Say something to Dost").fill("set a timer for 10 minutes");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("timer")).toContainText(/(10:00|9:5\d)/);
  await expect(page.locator(".ring-left")).toHaveCount(1);
  await page.getByRole("button", { name: "Stop the timer" }).click();
  await expect(page.getByRole("timer")).toHaveCount(0);
});

test("a focus session by hand, from its pane", async ({ page }) => {
  await page.goto("/#time");
  await expect(page.locator(".focus-days li")).toHaveCount(7);            // the last 7 days, today last
  await expect(page.locator(".focus-days li.today")).toContainText(/^Today: /);
  await page.getByRole("button", { name: "25 minutes" }).click();
  await expect(page.locator(".pane [role=timer]")).toContainText(/(25:00|24:5\d)/);
  expect((await state(page)).timer.kind).toBe("focus");
  await expect(page.locator(".glasses[data-on]")).toHaveCount(1);         // he puts his glasses on
  await page.locator(".pane").getByRole("button", { name: "Stop focusing" }).click();
  await expect(page.getByRole("timer")).toHaveCount(0);
  await expect(page.locator(".glasses[data-on]")).toHaveCount(0);
});

test("settings are saved, checked, and put back", async ({ page }) => {
  await page.goto("/#settings");
  const hello = page.getByRole("switch", { name: "Say hello when you come back" });
  await hello.click();
  await expect(hello).not.toBeChecked();
  await page.getByLabel("Wakes above").fill("10");
  await page.getByLabel("Wakes above").blur();
  await expect(page.locator(".pane .problem")).toContainText("wake-up light must not be below");
  await page.reload();
  await expect(hello).not.toBeChecked();
  page.on("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Reset settings" }).click();
  await expect(hello).toBeChecked();
});

test("less transparency is remembered in this window", async ({ page }) => {
  await page.goto("/#settings");
  await page.getByRole("switch", { name: /Less transparency/ }).click();
  await expect(page.locator(".app")).toHaveAttribute("data-solid", "true");
  await page.reload();
  await expect(page.locator(".app")).toHaveAttribute("data-solid", "true");
  await page.getByRole("switch", { name: /Less transparency/ }).click();
  await expect(page.locator(".app")).not.toHaveAttribute("data-solid", "true");
});

test("the tables can be downloaded", async ({ page }) => {
  await page.goto("/#memory");
  await page.getByRole("radio", { name: "Numbers" }).check();
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: /Everything that was said/ }).click()]);
  expect(file.suggestedFilename()).toBe("dost_interactions.csv");
});

test("what you tell him about you is listed, and can be taken back", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Say something to Dost").fill("my favourite food is biryani");
  await page.keyboard.press("Enter");
  await expect(page.locator(".bubble")).toContainText("Your favourite food is biryani");
  await page.goto("/#memory");
  await page.getByRole("radio", { name: "About you" }).check();
  await expect(page.locator(".facts")).toContainText("Favourite food");
  await page.getByLabel("What", { exact: true }).fill("Maths exam");
  const soon = new Date(Date.now() + 5 * 86400_000);
  await page.getByLabel("When").fill(`${soon.getFullYear()}-${String(soon.getMonth() + 1).padStart(2, "0")}-${String(soon.getDate()).padStart(2, "0")}`);
  await page.getByRole("button", { name: "Count down" }).click();
  await expect(page.locator(".dates")).toContainText("In 5 days");
  await page.getByRole("button", { name: "Forget: favourite food" }).click();
  await expect(page.locator(".facts")).toHaveCount(0);
  await page.getByRole("button", { name: "Forget maths exam" }).click();
  await expect(page.locator(".dates")).toHaveCount(0);
});

test("both games can be played from their pane", async ({ page }) => {
  await page.goto("/#play");
  await page.getByRole("button", { name: "Play rock, paper, scissors" }).click();
  await page.getByRole("button", { name: "Rock", exact: true }).click();
  await expect(page.locator(".throw")).toContainText(/draw|win/i);
  const g = (await state(page)).game;
  expect(g.kind).toBe("rps");
  expect(g.rounds).toBe(1);
  await expect(page.getByRole("button", { name: /^Play: rock, paper, scissors, you \d, Dost \d$/ })).toBeVisible();
  await page.getByRole("button", { name: "Stop playing" }).click();
  await page.getByRole("button", { name: "Play reaction" }).click();
  await expect(page.locator(".reaction[data-phase=go]")).toBeVisible({ timeout: 8000 });
  await page.keyboard.press("Space");
  await expect(page.locator(".tap-pad b")).toHaveText(/^\d+ ms$/);
  await expect(page.locator(".game .score")).toContainText("Your best:");
  await page.getByRole("button", { name: "Stop playing" }).click();
  await expect(page.getByRole("button", { name: "Play reaction" })).toBeVisible();
});
