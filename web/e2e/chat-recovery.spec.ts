import { randomUUID } from "node:crypto";
import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { acceptNotice } from "./notice";

test("rejects oversized messages and restores the saved transcript after reload", async ({ page }) => {
  await page.goto("/app");
  await acceptNotice(page);
  const input = page.getByRole("textbox", { name: "Message" });
  const send = page.getByRole("button", { name: "Send", exact: true });
  await input.fill("a".repeat(10_000));
  await expect(page.getByText("Keep your message to 2,000 characters or fewer.")).toBeVisible();
  await expect(send).toBeDisabled();

  await input.fill("Where is my order ORD-1042?");
  await send.click();
  await expect(page.getByText(/out for delivery/i)).toBeVisible();
  await page.reload();
  await expect(page.getByText(/out for delivery/i)).toBeVisible();
});

test("refresh during a turn restores the conversation without resending the request", async ({ page }) => {
  await page.goto("/app");
  await acceptNotice(page);
  const input = page.getByRole("textbox", { name: "Message" });
  const send = page.getByRole("button", { name: "Send", exact: true });
  await input.fill("Where is my order ORD-1042?");
  await send.click();
  await expect(page.getByText(/out for delivery/i)).toBeVisible();

  let submissions = 0;
  await page.route("**/api/v1/chat/stream", () => { submissions++; });
  await input.fill("How long does a refund take?");
  await send.click();
  await expect.poll(() => submissions).toBe(1);
  await page.reload();
  await expect(page.getByText(/out for delivery/i)).toBeVisible();
  await expect(page.getByText(/last request may have been interrupted/i)).toBeVisible();
  expect(submissions).toBe(1);
});

test("downloads saved sample data and keeps erased history out of a reloaded chat", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Export Test");
  await page.getByLabel("Email").fill(`export-${randomUUID()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill("care-pass-123");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page).toHaveURL(/\/app$/);
  await acceptNotice(page);
  await page.getByRole("textbox", { name: "Message" }).fill("How long does a refund take for a cancelled medicine order?");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.locator(".entry-a .answer").last()).toContainText(/refund/i);

  const nav = page.locator("nav.nav");
  await nav.getByRole("tab", { name: "Health" }).click();
  const downloadEvent = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download my data" }).click();
  const download = await downloadEvent;
  expect(download.suggestedFilename()).toBe("sahay-my-data.json");
  const file = JSON.parse(await readFile(await download.path(), "utf8"));
  expect(file.conversation_threads).toHaveLength(1);

  const erase = page.getByRole("button", { name: "Erase chat history" });
  await erase.click();
  await erase.click();
  await expect(page.getByRole("status").filter({ hasText: /Erased 1 conversation/ })).toBeVisible();
  await page.reload(); // the address keeps the open view
  await nav.getByRole("tab", { name: "Chat" }).click();
  await expect(page.getByRole("textbox", { name: "Message" })).toBeVisible();
  await expect(page.locator(".entry-a")).toHaveCount(0);
});
