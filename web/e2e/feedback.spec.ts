import { expect, test } from "@playwright/test";
import { acceptNotice } from "./notice";

test.beforeEach(async ({ page }) => { await acceptNotice(page); });

test("a thumbs-down turn reaches the review queue and becomes an eval case", async ({ page }) => {
  const asked = `Where is my order ORD-1042? ref ${Date.now() % 1000}`;
  await page.goto("/app");
  await page.getByRole("textbox", { name: "Message" }).fill(asked);
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByRole("button", { name: "Not helpful" }).last().click();

  await page.getByRole("tab", { name: "Operations" }).click();
  const panel = page.getByRole("region", { name: "Thumbs-down review" });
  const item = panel.locator("article").filter({ hasText: asked });
  await expect(item).toContainText("get_order_status");
  await item.getByRole("button", { name: "Approve as eval case" }).click();
  await expect(panel.getByRole("status")).toHaveText("Saved as an eval case.");
  await expect(item).toHaveCount(0);
});
