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
  await page.getByRole("radio", { name: "Conversations" }).check();
  await expect(page.locator(".entry").first()).toContainText("what is 12 times 7");
  await expect(page.locator("[data-sat=memory]")).toHaveAttribute("aria-label", /[1-9]\d* talks? today/);
});

test("every lens opens from its satellite or button and the keyboard, and closes with Escape", async ({ page }) => {
  await page.goto("/");
  for (const [name, title] of [[/^Room/, "Room"], [/^Timer/, "Timer"], [/^Music/, "Music"], [/^Memory/, "Memory"], [/^Device/, "Device"], [/^Settings$/, "Settings"], [/^Help$/, "Help"]] as const) {
    const opener = page.getByRole("button", { name }).first();
    await opener.focus();
    await page.keyboard.press("Enter");
    await expect(heading(page)).toHaveText(title);
    await expect(heading(page)).toBeFocused();
    await expect(page.locator(".lens .problem")).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(page.locator(".lens")).toHaveCount(0);
    await expect(opener).toBeFocused();
  }
});

test("the beads on a lens go to the others, and Back goes back", async ({ page }) => {
  await page.goto("/#room");
  await expect(heading(page)).toHaveText("Room");
  await page.locator(".beads").getByRole("button", { name: "Music" }).click();
  await expect(heading(page)).toHaveText("Music");
  await expect(page.locator(".app")).toHaveAttribute("data-side", "right");
  await page.goBack();
  await expect(heading(page)).toHaveText("Room");
  await expect(page.locator(".app")).toHaveAttribute("data-side", "left");
  await page.goto("/#talk");
  await expect(heading(page)).toHaveText("Memory");             // the old addresses still work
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

test("a timer by words, stopped by hand", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Say something to Dost").fill("set a timer for 10 minutes");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("timer")).toContainText(/(10:00|9:5\d)/);
  await page.getByRole("button", { name: "Stop the timer" }).click();
  await expect(page.getByRole("timer")).toHaveCount(0);
});

test("a focus session by hand, from its lens", async ({ page }) => {
  await page.goto("/#time");
  await page.getByRole("button", { name: "25 minutes" }).click();
  await expect(page.locator(".lens [role=timer]")).toContainText(/(25:00|24:5\d)/);
  expect((await state(page)).timer.kind).toBe("focus");
  await page.locator(".lens").getByRole("button", { name: "Stop focusing" }).click();
  await expect(page.getByRole("timer")).toHaveCount(0);
});

test("settings are saved, checked, and put back", async ({ page }) => {
  await page.goto("/#settings");
  const hello = page.getByRole("switch", { name: "Say hello when you come back" });
  await hello.click();
  await expect(hello).not.toBeChecked();
  await page.getByLabel("Wakes above").fill("10");
  await page.getByLabel("Wakes above").blur();
  await expect(page.locator(".lens .problem")).toContainText("wake-up light must not be below");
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
  await page.getByRole("radio", { name: "In numbers" }).check();
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: /Everything that was said/ }).click()]);
  expect(file.suggestedFilename()).toBe("dost_interactions.csv");
});
