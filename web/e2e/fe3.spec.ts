import { expect, test } from "@playwright/test";
import { acceptNotice } from "./notice";

test.beforeEach(async ({ page }) => { await acceptNotice(page); });

test("test_fe3_confirm_write_requires_explicit_choice", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (message) => { if (message.type() === "error") consoleErrors.push(message.text()); });
  page.on("pageerror", (error) => consoleErrors.push(error.message));
  await page.goto("/app");
  const message = page.getByRole("textbox", { name: "Message" });
  await message.fill("Cancel order ORD-1043");
  await expect(page.getByRole("button", { name: "Send" })).toBeEnabled({ timeout: 10_000 });
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("Confirmation needed")).toBeVisible({ timeout: 20_000 });
  await page.getByRole("button", { name: "Yes, go ahead" }).click();
  await expect(page.getByText("Confirmation needed")).toHaveCount(0, { timeout: 20_000 });
  await expect(page.getByText(/cancelled|canceled/i).last()).toBeVisible({ timeout: 20_000 });
  expect(consoleErrors).toEqual([]);
});

test("test_fe3_emergency_path_shows_urgent_guidance", async ({ page }) => {
  const consoleErrors: string[] = [];
  page.on("console", (message) => { if (message.type() === "error") consoleErrors.push(message.text()); });
  page.on("pageerror", (error) => consoleErrors.push(error.message));
  await page.goto("/app");
  await page.getByRole("textbox", { name: "Message" }).fill("My father has chest pain and can't breathe");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Emergency" })).toBeVisible({ timeout: 20_000 });
  // inside the conversation: the footer under the composer always says "call 112"
  await expect(page.locator(".entries").getByText(/call 112/i).first()).toBeVisible({ timeout: 20_000 });
  expect(consoleErrors).toEqual([]);
});
