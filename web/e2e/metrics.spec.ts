import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("the footer leads to measured values, each dated and sourced, and the page is accessible", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "What we measured" }).click();
  await expect(page.getByRole("heading", { name: "What we measured" })).toBeVisible();
  const cost = page.getByRole("region", { name: "Cost" });
  await expect(cost).toContainText("about ₹0.65");
  await expect(cost).toContainText("2026-12-11");
  await expect(page.getByText("has not been measured")).toBeVisible();
  await page.mouse.move(640, 360);
  await page.mouse.wheel(0, 4000);
  await expect(page.getByRole("link", { name: "Back to Sahay" })).toBeInViewport();  // the app shell does not scroll by itself
  const found = await new AxeBuilder({ page }).analyze();
  expect(found.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
  await page.screenshot({ path: process.env.METRICS_SHOT ?? "test-results/metrics.png", fullPage: true });
});
