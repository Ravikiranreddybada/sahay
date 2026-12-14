import { expect, test } from "@playwright/test";

test("test_fe5_locale_switch_and_offline_reconnect_copy", async ({ page, context }) => {
  await page.goto("/app");
  await page.getByLabel("Language", { exact: true }).selectOption("hi");
  await expect(page.getByRole("heading", { level: 2 })).toContainText("नमस्ते, मैं सहाय हूँ");
  await expect(page.getByRole("textbox", { name: "संदेश" })).toHaveAttribute("placeholder", /संदेश/);
  await expect(page.getByRole("tab", { name: "परिवार का स्वास्थ्य", exact: true })).toBeVisible();
  await page.locator("nav.nav").getByRole("tab", { name: "स्वास्थ्य", exact: true }).click();
  await expect(page.getByRole("heading", { name: "परिवार का स्वास्थ्य रिकॉर्ड" })).toBeVisible();
  await page.locator("nav.nav").getByRole("tab", { name: "बातचीत", exact: true }).click();
  await context.setOffline(true);
  await expect(page.getByRole("status")).toContainText("आप ऑफलाइन हैं");
  await context.setOffline(false);
  await expect(page.getByRole("status")).toContainText("कनेक्शन वापस आ गया है");
  await page.getByLabel("भाषा").selectOption("hinglish");
  await expect(page.getByRole("heading", { level: 2 })).toContainText("Hi, main Sahay hoon");
});
