import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("a reminder is set only after yes, a dose is marked taken, and it can be stopped", async ({ page }) => {
  await page.goto("/app");  // the notice is accepted once, in the chat
  await page.getByRole("textbox", { name: "Message" }).fill("Where is my order ORD-1042?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".entries")).toContainText("ORD-1042");
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  await page.getByRole("tab", { name: /Venkat/ }).click();

  const panel = page.getByRole("region", { name: "Medicine reminders" });
  const stop = panel.getByRole("button", { name: "Stop reminding" });
  await panel.getByLabel("Medicine").selectOption({ index: 0 });
  await panel.getByLabel("Time 1").fill("00:00");
  await panel.getByLabel("Refill date (optional)").fill(new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date()));  // the server counts days in India
  await panel.getByRole("button", { name: "Set reminder" }).click();
  const ask = panel.getByRole("group", { name: "Confirm reminder" });
  await expect(ask).toContainText("every day at 00:00");
  await expect(stop).toHaveCount(0);  // nothing saved yet
  await ask.getByRole("button", { name: "Yes, remind me" }).click();

  await expect(panel).toContainText("Refill by");
  await panel.getByRole("button", { name: "Taken at 00:00" }).click();
  await expect(panel).toContainText("taken");
  const found = await new AxeBuilder({ page }).include("[aria-label='Medicine reminders']").analyze();
  expect(found.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
  await panel.screenshot({ path: process.env.MED_SHOT ?? "test-results/med.png" });
  await stop.click();
  await expect(stop).toHaveCount(0);
});
