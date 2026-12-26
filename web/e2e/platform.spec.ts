import { expect, test, type Page } from "@playwright/test";

/** The organisation demo: four assistants with no login, and the console that changes them. */
const SHOTS = process.env.SHOTS_DIR ?? "test-results/site";
const log = (page: Page) => page.getByRole("log", { name: "Conversation" });

/** The first message of a visitor is held until the notice is accepted, when the server asks for that. */
async function acceptIfAsked(page: Page) {
  const answer = await page.waitForResponse((r) => r.url().endsWith("/v1/me/disclaimer") && r.request().method() === "GET" && r.ok());
  const notice = (await answer.json()) as { required: boolean; accepted: boolean };
  if (notice.required && !notice.accepted) await page.getByRole("button", { name: "I accept" }).click();
}

test("Try product opens the assistant on the same page, with no login", async ({ page }) => {
  await page.goto("/");
  const button = page.getByRole("banner").getByRole("link", { name: "Try product" });
  const ready = acceptIfAsked(page);
  await button.click();
  await expect(page).toHaveURL(/\/$/);
  const panel = page.getByRole("dialog", { name: "Try the assistant" });
  await expect(panel.getByRole("textbox")).toBeFocused();
  await ready;
  await panel.getByRole("button", { name: "What are the visiting hours?" }).click();
  await expect(log(page)).toContainText("17:00 to 19:00", { timeout: 30_000 });
  await expect(log(page)).toContainText("From: Visiting hours");
  await panel.getByLabel("Organisation").selectOption("harborline");
  await expect(panel.getByRole("heading", { name: "Harborline Health Cover" })).toBeVisible();
  await expect(log(page)).not.toContainText("17:00 to 19:00");
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  await expect(button).toBeFocused();
});

test("a visit is booked only after a yes, and the steps are shown", async ({ page }) => {
  const ready = acceptIfAsked(page);
  await page.goto("/demo?org=sunrise&q=Find%20a%20cardiologist");
  await ready;
  await log(page).getByRole("button", { name: /^Book Dr\. Ishaan Varma/ }).first().click({ timeout: 30_000 });
  const confirm = page.getByRole("group", { name: "Confirmation needed" });
  await expect(log(page)).toContainText(/Book Dr\. Ishaan Varma, \w{3} \d+ \w{3}, \d\d:\d\d/); // words, not the id of the slot
  await expect(log(page)).not.toContainText("Book slot");
  await expect(log(page).getByText("Chosen")).toHaveCount(1);
  await expect(log(page).getByRole("button", { name: /^Book Dr\./ })).toHaveCount(0); // an old offer cannot be pressed
  await expect(confirm).toContainText("Ishaan Varma");
  await confirm.getByRole("button", { name: "Yes, go ahead" }).click();
  await expect(log(page)).toContainText(/booked/i, { timeout: 30_000 });
  await expect(confirm).toHaveCount(0);
  await expect(page.getByRole("complementary", { name: "What the engine did" })).toContainText("book_consultation");
  await page.screenshot({ path: `${SHOTS}/demo-booked.png` });

  // Another organisation starts clean and does not know this booking.
  // It is another account, so it shows its own notice.
  const next = acceptIfAsked(page);
  await page.getByRole("radio", { name: /Greenleaf/ }).check();
  await expect(log(page)).not.toContainText(/booked/i);
  await next;
  await page.getByRole("textbox", { name: "Message Greenleaf Family Clinic" }).fill("Show my appointments");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(log(page)).toContainText("no appointments", { timeout: 30_000 });
});

test("an answer opens its source, takes a rating, and leads to the next question", async ({ page }) => {
  const ready = acceptIfAsked(page);
  await page.goto("/demo?org=greenleaf&q=What%20medicines%20am%20I%20taking%3F");
  await ready;
  await expect(log(page).getByRole("listitem").filter({ hasText: "Glycomet 500 (metformin)" })).toContainText("1 tablet after dinner", { timeout: 30_000 });
  await expect(log(page).getByRole("paragraph").filter({ hasText: /^Interaction coverage is unknown/ })).toBeVisible();
  const rated = page.waitForResponse((r) => r.url().endsWith("/v1/feedback"));
  await log(page).getByRole("button", { name: "Helpful", exact: true }).click();
  expect((await rated).ok()).toBe(true);
  await expect(log(page)).toContainText("Thank you");

  await log(page).getByRole("list", { name: "Ask next" }).getByRole("button", { name: "Do you take walk-in patients?" }).click();
  await expect(page.getByRole("textbox", { name: "Message Greenleaf Family Clinic" })).toBeFocused();
  await log(page).getByRole("button", { name: "Walk in patients" }).click({ timeout: 30_000 });
  await expect(log(page)).toContainText("Version 1");
});

test("a question that got no answer can be asked again, once", async ({ page }) => {
  const ready = acceptIfAsked(page);
  await page.goto("/demo");
  await ready;
  await page.route("**/v1/chat/stream", (route) => route.abort(), { times: 1 });
  await page.getByRole("button", { name: "What are the visiting hours?" }).click();
  await log(page).getByRole("button", { name: "Try again" }).click();
  await expect(log(page)).toContainText("17:00 to 19:00", { timeout: 30_000 });
  await expect(log(page).getByText("What are the visiting hours?", { exact: true })).toHaveCount(1);
});

test("the notice of a sleeping server covers nothing", async ({ page }) => {
  await page.route("**/api/readyz", () => undefined); // never answers
  for (const [width, path] of [[1440, "/demo"], [390, "/demo"], [1440, "/demo?org=sunrise&walk=1"]] as const) {
    await page.setViewportSize({ width, height: 860 });
    await page.goto(path);
    const notice = page.getByText("Waking the server.");
    await expect(notice).toBeVisible();
    const box = (await notice.boundingBox())!;
    const first = (await (path.includes("walk") ? page.getByRole("navigation", { name: "Guided demo" }) : page.getByRole("heading", { name: "Talk to Sahay" }).locator("xpath=../../..")).boundingBox())!;
    expect(first.y, `${path} at ${width}`).toBeGreaterThanOrEqual(box.y + box.height);
  }
});

test("a reader who scrolled up is not moved, and can return to the end", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 700 });
  const ready = acceptIfAsked(page);
  await page.goto("/demo?org=sunrise&q=Find%20a%20cardiologist");
  await ready;
  await expect(log(page).getByText("Which one do you want?")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("textbox", { name: "Message Sunrise Hospital" }).fill("What medicines am I taking?");
  await page.keyboard.press("Enter");
  await expect(log(page).getByText("Interaction coverage is unknown")).toBeVisible({ timeout: 30_000 });
  await log(page).evaluate((el) => el.scrollTo(0, 0));
  await page.getByRole("button", { name: "Go to the latest message" }).click();
  await expect(page.getByRole("button", { name: "Go to the latest message" })).toHaveCount(0);
  await expect(log(page).getByText("Interaction coverage is unknown")).toBeInViewport();
});

test("the demo hub filters and runs a task", async ({ page }) => {
  await page.goto("/demos");
  await expect(page.getByRole("link", { name: /^Run:/ })).toHaveCount(6);
  await page.getByRole("button", { name: "Safety" }).click();
  await expect(page.getByRole("link", { name: /^Run:/ })).toHaveCount(1);
  await page.getByRole("link", { name: "Run: Report an emergency" }).click();
  await expect(log(page)).toContainText("112", { timeout: 30_000 });
});

test("the console changes the brand and an agent, and the assistant follows", async ({ page }) => {
  await page.goto("/console?org=sunrise");
  const nav = page.getByRole("navigation", { name: "Console" });
  await expect(page.getByRole("button", { name: "Choose agents" })).toBeVisible({ timeout: 30_000 });
  await nav.getByRole("button", { name: "Brand" }).click();
  await page.getByRole("radio", { name: "plum" }).check();
  await page.getByLabel("Greeting").fill("Welcome to the test desk.");
  await page.screenshot({ path: `${SHOTS}/console-brand.png` });
  await page.getByRole("button", { name: "Save the brand" }).click();
  await expect(page.getByText("Saved. The assistant uses it now.")).toBeVisible();
  await nav.getByRole("button", { name: "Agents" }).click();
  await page.getByRole("switch", { name: "Billing and insurance agent" }).click();
  await expect(page.getByRole("switch", { name: "Billing and insurance agent" })).toHaveAttribute("aria-checked", "false");

  await nav.getByRole("button", { name: "Knowledge" }).click();
  await page.getByLabel("Test a question").fill("visiting hours");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByText("17:00 to 19:00", { exact: false }).first()).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/console-knowledge.png`, fullPage: true });

  const ready = acceptIfAsked(page);
  await page.getByRole("link", { name: "Open the assistant" }).click();
  await ready;
  await expect(log(page)).toContainText("Welcome to the test desk.");
  await page.getByRole("textbox", { name: "Message Sunrise Hospital" }).fill("What is the status of my claim CLM-55020?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(log(page)).toContainText("has not switched on", { timeout: 30_000 });
  await page.getByRole("textbox", { name: "Message Sunrise Hospital" }).fill("I want to talk to a person");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(log(page)).toContainText("HND-", { timeout: 30_000 });

  await page.goto("/console?org=sunrise");
  await nav.getByRole("button", { name: "Requests" }).click();
  await expect(page.getByRole("rowheader", { name: /^HND-/ })).toBeVisible();
  await nav.getByRole("button", { name: "Analytics" }).click();
  await expect(page.getByRole("heading", { name: "Messages each day" })).toBeVisible();
  await page.getByRole("button", { name: "Sample data" }).click();
  await expect(page.getByText("They do not measure Sahay.")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/console-analytics.png`, fullPage: true });
  await nav.getByRole("button", { name: "Overview" }).click();
  await page.getByRole("button", { name: "Undo all my changes" }).click();
  await expect(page.getByText("Back to the start values.")).toBeVisible();
});

test("pictures of every public page, wide and narrow", async ({ page }) => {
  test.setTimeout(240_000);
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const [name, width] of [["wide", 1440], ["narrow", 390]] as const) {
    await page.setViewportSize({ width, height: 900 });
    for (const path of ["", "platform", "solutions", "agents", "demo", "demos", "integrations", "analytics", "console", "architecture", "security", "developers", "login", "app"]) {
      await page.goto(`/${path}`);
      await page.waitForLoadState("networkidle");
      expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${path} at ${width}`).toBeLessThanOrEqual(1);
      await page.screenshot({ path: `${SHOTS}/${name}-${path || "home"}.png`, fullPage: true });
    }
  }
});
