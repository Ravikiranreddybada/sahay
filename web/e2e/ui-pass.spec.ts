import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { acceptNotice } from "./notice";

/** Used with expect.poll, because text that still fades in has less contrast for a moment. */
const serious = async (page: Page) => (await new AxeBuilder({ page }).analyze()).violations
  .filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => `${v.id}: ${v.nodes[0]?.target}`);

/** Every page error and every blocked style or script fails the test. */
function watch(page: Page) {
  const bad: string[] = [];
  page.on("pageerror", (e) => bad.push(e.message));
  page.on("console", (m) => { if (m.type() === "error" && !/404|Failed to load resource/.test(m.text())) bad.push(m.text()); });
  return bad;
}

test("app: search opens a page and asks a question, Back returns, and a source opens its passage", async ({ page }) => {
  const bad = watch(page);
  await page.goto("/app");
  await expect(page.getByRole("textbox", { name: "Message" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  const accept = page.getByRole("button", { name: "I accept" }); // only the demo shows it
  if (await accept.isVisible()) await accept.click();
  await expect(accept).toBeHidden();
  await page.keyboard.press("Control+k");
  const search = page.getByRole("dialog");
  await search.getByRole("combobox").fill("health");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/view=health/);
  await expect(page.getByRole("tab", { name: "Health", exact: true })).toHaveAttribute("aria-selected", "true");
  await page.reload();
  await expect(page.getByRole("tab", { name: "Health", exact: true })).toHaveAttribute("aria-selected", "true");
  await page.goBack();
  await expect(page.getByRole("tab", { name: "Chat", exact: true })).toHaveAttribute("aria-selected", "true");

  await page.keyboard.press("Control+k");
  await search.getByRole("combobox").fill("refund");
  await page.keyboard.press("Enter");
  await expect(search).toBeHidden();
  await page.locator(".cite").first().click();
  await expect(page.locator(".source").first()).toContainText("5-7 working days");
  await expect.poll(() => serious(page)).toEqual([]);
  expect(bad).toEqual([]);
});

test("app: a lab row, a trace filter, an evaluation case and a document all open", async ({ page }) => {
  const bad = watch(page);
  await page.goto("/app?view=health");
  await page.getByRole("button", { name: /HbA1c/ }).click();
  await expect(page.locator(".drill-more")).toContainText("Sahay Labs Bangalore");
  await page.goto("/app?view=evals");
  await page.getByRole("button", { name: /^Failed/ }).click();
  await page.getByRole("button", { name: /^All/ }).click();
  await page.locator(".drill").first().click();
  await expect(page.locator(".drill-more")).toContainText("Checks");
  await page.goto("/app?view=knowledge");
  await page.locator(".drill").first().click();
  await page.locator(".passages summary").first().click();
  await expect(page.locator(".passages .drill-text").first()).toBeVisible();
  await expect.poll(() => serious(page)).toEqual([]);
  expect(bad).toEqual([]);
});

test("site: the hero field asks the real assistant, and the text is not in the address", async ({ page }) => {
  const bad = watch(page);
  await page.goto("/");
  await page.getByLabel("Ask Sunrise Hospital").fill("What are the visiting hours?");
  await page.keyboard.press("Enter");
  const panel = page.getByRole("dialog", { name: "Try the assistant" });
  await acceptNotice(page);
  await expect(panel.getByText(/From:/)).toBeVisible();
  expect(new URL(page.url()).search).toBe("");
  await page.keyboard.press("Escape");
  await page.locator("summary", { hasText: "Are the patients real?" }).click();
  await expect(page.getByText(/every patient is synthetic\. Do not/)).toBeVisible();
  await expect.poll(() => serious(page)).toEqual([]);
  expect(bad).toEqual([]);
});

test("console: a change of workspace keeps the view, and Back returns to the workspace", async ({ page }) => {
  await page.goto("/console?org=sunrise");
  const workspace = page.getByLabel("Workspace");
  await expect(page.getByRole("button", { name: "Choose agents" })).toBeVisible();
  await page.getByRole("navigation", { name: "Console" }).getByRole("button", { name: "Knowledge" }).click();
  await workspace.selectOption("bluebell");
  await expect(page).toHaveURL(/org=bluebell/);
  await expect(page).toHaveURL(/view=knowledge/);
  await expect(page.getByRole("heading", { name: "Knowledge", exact: true }).first()).toBeVisible();
  await page.goBack();
  await expect(page).toHaveURL(/org=sunrise/);
  await expect(workspace).toHaveValue("sunrise");
  await expect(page.getByRole("heading", { name: "Knowledge", exact: true }).first()).toBeVisible();
});

test("site: Try product keeps an open conversation", async ({ page }) => {
  await page.goto("/");
  await page.waitForLoadState("networkidle"); // before its script is ready, the link opens the full demo page
  await page.getByRole("button", { name: "Ask Sahay" }).click();
  const panel = page.getByRole("dialog", { name: "Try the assistant" });
  await panel.getByPlaceholder("Type a question").fill("What are the visiting hours?");
  await page.getByRole("main").getByRole("link", { name: "Explore live demo" }).click();
  await expect(panel.getByPlaceholder("Type a question")).toHaveValue("What are the visiting hours?");
});

test("console: the address keeps the view, and a document opens", async ({ page }) => {
  const bad = watch(page);
  await page.goto("/console?org=sunrise");
  const menu = page.getByRole("navigation", { name: "Console" });
  await menu.getByRole("button", { name: "Brand" }).click();
  await menu.getByRole("button", { name: "Knowledge" }).click();
  await expect(page).toHaveURL(/view=knowledge/);
  await page.locator("summary", { hasText: "Visiting hours and entry" }).click();
  await expect(page.locator("details[open] p").first()).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Brand", level: 1 })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Brand", level: 1 })).toBeVisible();
  await page.getByLabel("Workspace").selectOption({ label: "Bluebell Diagnostics" });
  await expect(page).toHaveURL(/org=bluebell/);
  await expect.poll(() => serious(page)).toEqual([]);
  expect(bad).toEqual([]);
});

test("an address that does not exist says so and leads back", async ({ page }) => {
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { name: "This page does not exist" })).toBeVisible();
  await expect.poll(() => serious(page)).toEqual([]);
  await page.getByRole("link", { name: "Go to the start page" }).click();
  await expect(page).toHaveURL(/\/$/);
});

for (const width of [375, 768, 1440]) {
  test(`no page is wider than ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 860 });
    for (const path of ["/", "/demo", "/demos", "/metrics", "/analytics", "/console?view=analytics", "/console?view=reports", "/app?view=health", "/app?view=traces", "/login"]) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), path).toBeLessThanOrEqual(0);
    }
  });
}
