// The page and the real program together, with the simulated Dost.
import { expect, type Page, test } from "@playwright/test";

const state = async (page: Page) => (await page.request.get("/state")).json();

test("a typed question is answered on both bodies and remembered", async ({ page }) => {
  await page.goto("/#talk");
  await page.getByLabel("Say something to Dost").fill("what is 12 times 7");
  await page.keyboard.press("Enter");
  await expect(page.locator(".bubble")).toContainText("84");
  await expect(page.locator(".entry").last()).toContainText("what is 12 times 7");
  expect((await state(page)).face).toBe("happy");
});

test("every panel opens from the bar and from the keyboard, and closes with Escape", async ({ page }) => {
  await page.goto("/");
  for (const name of ["Talk", "Room", "Music", "Journal", "Device", "Settings", "Help"]) {
    const tab = page.getByRole("navigation").getByRole("button", { name });
    await tab.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { level: 2 })).toHaveText(name);
    await expect(page.getByRole("heading", { level: 2 })).toBeFocused();
    await expect(page.locator(".panel .problem")).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(page.locator(".panel")).toHaveCount(0);
    await expect(tab).toBeFocused();
  }
  await page.getByRole("button", { name: /^Thermometer/ }).click();
  await expect(page.getByRole("heading", { level: 2 })).toHaveText("Room");
  await page.goBack();
  await expect(page.locator(".panel")).toHaveCount(0);
});

test("patting his head makes him happy", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Pat Dost on the head" }).press("Enter");
  await expect.poll(async () => (await state(page)).face).toBe("love");
  await expect(page.locator("[data-part=heartL]")).toHaveAttribute("opacity", "1");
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

test("settings are saved, checked, and put back", async ({ page }) => {
  await page.goto("/#settings");
  const hello = page.getByRole("switch", { name: "Say hello when you come back" });
  await hello.click();
  await expect(hello).not.toBeChecked();
  await page.getByLabel("Wakes above").fill("10");
  await page.getByLabel("Wakes above").blur();
  await expect(page.locator(".panel .problem")).toContainText("wake-up light must not be below");
  await page.reload();
  await expect(hello).not.toBeChecked();
  page.on("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Reset settings" }).click();
  await expect(hello).toBeChecked();
});

test("the tables can be downloaded", async ({ page }) => {
  await page.goto("/#journal");
  const [file] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: /Everything that was said/ }).click()]);
  expect(file.suggestedFilename()).toBe("dost_interactions.csv");
});
