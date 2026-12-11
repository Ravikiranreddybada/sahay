import { expect, test } from "@playwright/test";

/**
 * Photo to record, against a stack whose model can read images (not the offline engine):
 *   BASE_URL=... PHOTO=/path/to/prescription.jpg npx playwright test -c playwright.target.config.ts photo-records
 * `backend/evals/photo_set.py` draws synthetic ones.
 */
test.skip(!process.env.BASE_URL || !process.env.PHOTO, "needs a stack with a vision model and a photo");

test("a photo is read into rows, saved only after checking, and the medicine check runs", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto("/app");
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  const panel = page.getByRole("region", { name: "Add a document" });
  await panel.getByLabel("Upload prescription or lab report").setInputFiles(process.env.PHOTO!);

  const first = panel.getByLabel("Medicine 1", { exact: true });
  await expect(first).toBeVisible({ timeout: 120_000 });
  await expect(first).not.toHaveValue("");
  await first.fill("Combiflam");  // the person corrects a row before saving
  await expect(page.getByRole("cell", { name: /Combiflam/ })).toHaveCount(0);

  await panel.getByRole("button", { name: "Save these rows to my record" }).click();
  await expect(panel.getByRole("status")).toContainText("medicine(s) added", { timeout: 60_000 });
  await expect(page.getByRole("cell", { name: /Combiflam/ }).first()).toBeVisible();
});
