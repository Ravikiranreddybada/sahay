import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

/**
 * Asking for a family member's records, with the code read from the local fake sender (dev only):
 *   BASE_URL=... OTP_FILE=<data dir>/fake_otp.jsonl npx playwright test -c playwright.target.config.ts consent-dev
 */
test.skip(!process.env.BASE_URL || !process.env.OTP_FILE, "needs a dev-mode stack and its fake OTP file");

test("access is granted only with the member's code, after withdrawing it", async ({ page }) => {
  await page.goto("/app");
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  const family = page.getByRole("region", { name: "Family access" });
  const stop = family.getByRole("button", { name: "Stop my access" });
  await expect(stop.or(family.getByRole("button", { name: "Ask for access" }))).toBeVisible();
  if (await stop.count()) {
    await stop.click();
    await family.getByRole("button", { name: "Yes, stop my access" }).click();
  }
  await family.getByRole("button", { name: "Ask for access" }).click();
  await family.getByRole("button", { name: /Send a code to/ }).click();
  await expect(family).toContainText("A code went to");

  const sent = readFileSync(process.env.OTP_FILE!, "utf8").trim().split("\n").at(-1)!;
  const code = JSON.parse(sent).message.match(/you agree: (\d{6})/)![1];
  await family.getByLabel("Consent code").fill(code === "000000" ? "111111" : "000000");
  await family.getByRole("button", { name: "Confirm" }).click();
  await expect(family.getByRole("alert")).toContainText("not valid");

  await family.getByLabel("Consent code").fill(code);
  await family.getByRole("button", { name: "Confirm" }).click();
  await expect(family.getByRole("status")).toContainText("Access granted");
  await expect(family).toContainText("Shares medications, labs, appointments");
});
