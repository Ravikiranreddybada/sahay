import { expect, test } from "@playwright/test";

test("a note is saved, an urgent one is refused, and forgetting removes it", async ({ page }) => {
  await page.goto("/app");  // the notice is accepted once, in the chat
  await page.getByRole("textbox", { name: "Message" }).fill("Where is my order ORD-1042?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".entries")).toContainText("ORD-1042");
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();

  const panel = page.getByRole("region", { name: "What Sahay remembers" });
  const box = panel.getByLabel("Something to remember");
  await box.fill("Please keep answers short.");
  await panel.getByRole("button", { name: "Remember" }).click();
  await expect(panel.getByRole("button", { name: "Forget: Please keep answers short." })).toBeVisible();
  await expect(box).toHaveValue("");

  await box.fill("I have chest pain and cannot breathe");
  await panel.getByRole("button", { name: "Remember" }).click();
  await expect(panel.getByRole("alert")).toContainText("112");

  await page.reload();  // it is kept on the server, not in the page
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  await panel.getByRole("button", { name: "Forget: Please keep answers short." }).click();
  await expect(panel).toContainText("Nothing saved.");
});
