import { expect, test } from "@playwright/test";

test.describe("before account forms hydrate", () => {
  test.use({ javaScriptEnabled: false });

  for (const [path, submitLabel] of [["/signup", "Create account"], ["/login", "Log in"]]) {
    test(`${path} blocks submission and uses POST`, async ({ page }) => {
      await page.goto(path);
      const form = page.locator("form");
      await expect(form).toHaveAttribute("method", "post");
      await expect(form.getByLabel("Password", { exact: true })).toBeDisabled();
      await expect(form.getByRole("button", { name: submitLabel, exact: true })).toBeDisabled();
    });
  }
});

test("deleting an account shows the confirmation even while other requests are still loading", async ({ page }) => {
  // one slow request on the Health tab answers after the account is gone, as on a slow server
  let release = () => {};
  const gate = new Promise<void>((done) => { release = done; });
  await page.route("**/v1/me/memory", async (route) => {
    await gate;
    await route.fulfill({ status: 401, json: { detail: "gone" } });
  });
  await page.route("**/v1/me/account", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response });
    release();
  });
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Delete Me");
  await page.getByLabel("Email").fill(`gone-${Date.now()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill("care-pass-123");
  await page.getByRole("button", { name: /Create account/ }).click();
  const health = page.locator("nav.nav").getByRole("tab", { name: "Health" });
  await health.click();
  await expect(health).toHaveAttribute("aria-selected", "true");
  await page.getByRole("button", { name: "Delete account" }).click();
  await page.getByRole("button", { name: "Delete my account for good" }).click();
  await expect(page).toHaveURL(/account=deleted/);
});
