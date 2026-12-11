import type { Page } from "@playwright/test";

/** The live demo asks each visitor to accept a notice before the first chat; accept it when it shows. */
export async function acceptNotice(page: Page) {
  await page.addLocatorHandler(page.getByRole("button", { name: "I accept" }), async (button) => { await button.click(); });
}
