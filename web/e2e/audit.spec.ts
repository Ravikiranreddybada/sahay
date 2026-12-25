import { expect, test, type Page } from "@playwright/test";
import { acceptNotice } from "./notice";

/**
 * Full UI audit: every link and button on the landing page, log in, sign up and the app
 * does what its label says. Runs against the local stack from playwright.config.ts
 * (offline model, demo auth on).
 */

function watchErrors(page: Page) {
  const errors: string[] = [];
  page.on("console", (m) => {
    // A 4xx the page shows to the person (wrong password, taken email) is expected here.
    if (m.type() === "error" && !/status of 40[19]/.test(m.text())) errors.push(m.text());
  });
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

async function openLanding(page: Page) {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
}

async function noHorizontalScroll(page: Page) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
}

test.beforeEach(async ({ page }) => { await acceptNotice(page); });

test.describe("landing", () => {
  test("every page in the menus opens, with one heading and no sideways scroll", async ({ page }) => {
    const errors = watchErrors(page);
    await openLanding(page);
    const links = await page.locator("#site-menu a").evaluateAll((all) => all.map((a) => a.getAttribute("href")!));
    expect(links.length).toBeGreaterThan(9);
    for (const href of links) {
      await page.goto(href);
      await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
      await noHorizontalScroll(page);
    }
    expect(errors).toEqual([]);
  });

  test("menus, sign up, log in and demo buttons go to the right pages", async ({ page }) => {
    await openLanding(page);
    const nav = page.getByRole("navigation", { name: "Main" });
    await nav.getByRole("button", { name: "Platform" }).click();
    await nav.getByRole("link", { name: /AI agents/ }).click();
    await expect(page).toHaveURL(/\/agents$/);
    await expect(nav.getByRole("button", { name: "Platform" })).toHaveAttribute("aria-expanded", "false");

    await openLanding(page);
    await page.getByRole("banner").getByRole("link", { name: "Log in" }).click();
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();

    await openLanding(page);
    const footer = page.locator("footer");
    await footer.getByRole("link", { name: "Create an account" }).click();
    await expect(page).toHaveURL(/\/signup$/);
    await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();

    await openLanding(page);
    await footer.getByRole("link", { name: "Open Sahay" }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByRole("textbox", { name: "Message" })).toBeVisible();

    await openLanding(page);
    await page.getByRole("link", { name: "Explore live demo" }).click();
    await expect(page).toHaveURL(/\/demo$/);
  });

  test("organisation tabs move with the arrow keys", async ({ page }) => {
    await openLanding(page);
    const tabs = page.getByRole("tablist", { name: "Demo organisations" });
    await tabs.getByRole("tab", { name: /Sunrise Hospital/ }).press("ArrowDown");
    await expect(tabs.getByRole("tab", { name: /Greenleaf/ })).toHaveAttribute("aria-selected", "true");
    await expect(page.locator("#org-panel")).toContainText("Family clinic for adults and children");
    await tabs.getByRole("tab", { name: /Greenleaf/ }).press("ArrowUp");
    await tabs.getByRole("tab", { name: /Sunrise/ }).press("ArrowUp");
    await expect(tabs.getByRole("tab", { name: /Harborline/ })).toBeFocused();
  });

  test("the engine picture shows the steps of each kind of message", async ({ page }) => {
    await openLanding(page);
    const engine = page.getByRole("group", { name: "Kind of message" });
    await engine.getByRole("button", { name: "An emergency" }).click();
    await expect(page.getByText("No model runs.", { exact: false }).first()).toBeVisible();
    await expect(page.locator("ol li[data-on='true']")).toHaveCount(2);
    await engine.getByRole("button", { name: "A booking" }).click();
    await expect(page.locator("ol li[data-on='true']")).toHaveCount(5);
  });

  test("mobile menu opens, links and closes", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await openLanding(page);
    await page.getByRole("button", { name: "Open menu" }).click();
    const menu = page.locator("#site-menu");
    await expect(menu).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(page.getByRole("button", { name: "Open menu" })).toBeFocused();
    await page.getByRole("button", { name: "Open menu" }).click();
    await menu.getByRole("link", { name: "Security" }).click();
    await expect(page).toHaveURL(/\/security$/);
    await expect(menu).toBeHidden();
    await page.getByRole("button", { name: "Open menu" }).click();
    await menu.getByRole("link", { name: /Log in/ }).click();
    await expect(page).toHaveURL(/\/login$/);
  });
});

test.describe("accounts", () => {
  test("sign up, use the app, log out, log back in", async ({ page }) => {
    const errors = watchErrors(page);
    const email = `audit-${Date.now()}@example.com`;
    await page.goto("/signup");
    await page.getByLabel("Your name").fill("Meera Iyer");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("short");
    await page.getByRole("button", { name: /Create account/ }).click();
    // The browser's own check stops a short password before anything is sent.
    await expect(page).toHaveURL(/\/signup$/);
    expect(await page.getByLabel("Password", { exact: true }).evaluate((el: HTMLInputElement) => el.validity.tooShort)).toBe(true);
    await page.getByLabel("Password", { exact: true }).fill("care-pass-123");
    await page.getByRole("button", { name: "Show" }).click();
    await expect(page.getByLabel("Password", { exact: true })).toHaveAttribute("type", "text");
    await page.getByLabel(/City/).fill("Chennai");
    await page.getByRole("button", { name: /Create account/ }).click();

    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByText("Meera Iyer", { exact: true })).toBeVisible();
    // A member has one area, so there is no switch between areas.
    await expect(page.getByRole("tab", { name: "Patient" })).toHaveCount(0);
    await page.reload();
    await expect(page.getByText("Meera Iyer", { exact: true })).toBeVisible();
    // A signed-up member has no demo families or seeded examples in their chat.
    await expect(page.getByText("Where is my order ORD-1042?")).toHaveCount(0);
    await expect(page.getByRole("combobox", { name: "Signed in as" })).toHaveCount(0);
    await page.getByRole("textbox", { name: "Message" }).fill("How long does a refund take for a cancelled medicine order?");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.locator(".entry-a .answer").last()).toContainText(/refund/i, { timeout: 20_000 });

    await page.getByRole("button", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/$/);

    await page.goto("/login");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("wrong-password");
    await page.getByRole("button", { name: /^Log in/ }).click();
    await expect(page.locator("form").getByRole("alert")).toContainText("don't match");
    await page.getByLabel("Password", { exact: true }).fill("care-pass-123");
    await page.getByRole("button", { name: /^Log in/ }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByText("Meera Iyer", { exact: true })).toBeVisible();

    await page.goto("/signup");
    await page.getByLabel("Your name").fill("Someone");
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill("another-pass-1");
    await page.getByRole("button", { name: /Create account/ }).click();
    await expect(page.locator("form").getByRole("alert")).toContainText("already exists");

    // Choosing a demo family leaves the signed-in account.
    await page.goto("/login");
    await page.getByRole("button", { name: /Ananya Rao/ }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByRole("combobox", { name: "Signed in as" })).toBeVisible();
    await expect(page.getByText("Meera Iyer", { exact: true })).toHaveCount(0);
    expect(errors).toEqual([]);
  });

  test("demo family and operations pickers sign in as them", async ({ page }) => {
    await page.goto("/login");
    await page.getByRole("button", { name: /Rahul Mehta/ }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByText("Rahul Mehta · Mumbai")).toBeVisible();

    await page.goto("/login");
    await page.getByRole("button", { name: /Operations team/ }).click();
    await expect(page).toHaveURL(/\/app$/);
    await expect(page.getByRole("tab", { name: "Operations" })).toHaveAttribute("aria-selected", "true");

    await page.goto("/signup");
    await page.getByRole("link", { name: "Log in" }).first().click();
    await expect(page).toHaveURL(/\/login$/);
    await page.getByRole("link", { name: "Create an account" }).click();
    await expect(page).toHaveURL(/\/signup$/);
    await page.getByRole("link", { name: "Sahay home" }).click();
    await expect(page).toHaveURL(/\/$/);
  });
});

test.describe("app", () => {
  test.beforeEach(async ({ page }) => {
    await page.addInitScript(() => { localStorage.removeItem("sahay.account"); localStorage.removeItem("sahay.persona"); });
  });

  test("every sidebar tab opens its page", async ({ page }) => {
    const errors = watchErrors(page);
    await page.goto("/app");
    const nav = page.locator("nav.nav");
    await nav.getByRole("tab", { name: "Health" }).click();
    await expect(page.locator(".page").first()).toBeVisible();
    await expect(page.getByRole("button", { name: /Download my data/ })).toBeVisible({ timeout: 15_000 });
    await nav.getByRole("tab", { name: "WhatsApp" }).click();
    await expect(page.getByRole("heading", { name: "Your vaccine reminders" })).toBeVisible();
    await expect(page.getByRole("button", { name: /Run reminder sweep/ })).toHaveCount(0);
    await nav.getByRole("tab", { name: "Chat" }).click();
    await expect(page.getByRole("textbox", { name: "Message" })).toBeVisible();

    await page.getByRole("tab", { name: "Operations" }).click();
    await nav.getByRole("tab", { name: "Traces" }).click();
    await expect(page.locator(".page").first()).toBeVisible();
    await nav.getByRole("tab", { name: "Evals" }).click();
    await expect(page.getByRole("tab", { name: /Golden/ })).toBeVisible();
    await nav.getByRole("tab", { name: "Knowledge" }).click();
    await expect(page.getByRole("button", { name: /Re-index/ })).toBeVisible();
    await page.getByRole("tab", { name: "Patient" }).click();
    await expect(nav.getByRole("tab", { name: "Chat" })).toBeVisible();
    expect(errors).toEqual([]);
  });

  test("brand mark goes home, persona switcher and language picker work", async ({ page }) => {
    await page.goto("/app");
    await page.getByLabel("Signed in as").selectOption("U1003");
    await expect(page.getByText("Fatima Shaikh · Hyderabad")).toBeVisible();
    const before = await page.getByRole("textbox", { name: /./ }).first().getAttribute("placeholder");
    await page.getByLabel(/Language/i).first().selectOption("hi");
    await expect(page.getByRole("textbox").first()).not.toHaveAttribute("placeholder", before ?? "");
    await page.getByRole("link", { name: "Sahay home" }).click();
    await expect(page).toHaveURL(/\/$/);
  });

  test("starters, categories, menu, rating and new chat", async ({ page }) => {
    const errors = watchErrors(page);
    await page.goto("/app");
    for (const cat of ["Family health", "Vaccines & surgery", "Emergencies", "Orders & claims"]) {
      await page.getByRole("tab", { name: cat }).click();
      await expect(page.getByRole("tab", { name: cat })).toHaveAttribute("aria-selected", "true");
    }
    await page.getByRole("button", { name: "Where is my order ORD-1042?" }).click();
    const answer = page.locator(".entry-a .answer").last();
    await expect(answer).toContainText("ORD-1042", { timeout: 20_000 });
    await page.getByRole("button", { name: "Helpful" }).last().click();
    await expect(page.getByRole("button", { name: "Helpful" }).last()).toHaveAttribute("aria-pressed", "true");

    await page.getByLabel("More options").click(); // the open menu does not cover or block the button beside it
    await page.getByRole("button", { name: "New chat" }).click();
    await expect(page.locator(".entry-a")).toHaveCount(0);
    await expect(page.getByText("How can I help you today?")).toBeVisible();
    expect(errors).toEqual([]);
  });

  test("write needs a yes, and the source panel omits diagnostic data", async ({ page }) => {
    await page.goto("/app");
    await page.getByRole("textbox", { name: "Message" }).fill("Cancel order ORD-1043");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.getByText("Confirmation needed")).toBeVisible({ timeout: 20_000 });
    await page.getByRole("button", { name: "No, don’t" }).click();
    await expect(page.getByText("Confirmation needed")).toHaveCount(0, { timeout: 20_000 });
    const rail = page.getByRole("complementary", { name: "Answer sources" });
    await expect(rail.getByText(/Tokens|Cost|Live tool calls|^Trace$/)).toHaveCount(0);
  });

  test("details rail never overlaps the chat on desktop", async ({ page }) => {
    for (const width of [1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/app");
      const pad = await page.locator("section.pad").boundingBox();
      const rail = await page.getByRole("complementary", { name: "Answer sources" }).boundingBox();
      expect(pad && rail).toBeTruthy();
      expect(pad!.x + pad!.width).toBeLessThanOrEqual(rail!.x + 1);
      expect(rail!.x + rail!.width).toBeLessThanOrEqual(width + 1);
      await noHorizontalScroll(page);
    }
  });

  test("details drawer and side menu open and close on small screens", async ({ page }) => {
    await page.setViewportSize({ width: 1024, height: 800 });
    await page.goto("/app");
    const rail = page.getByRole("complementary", { name: "Answer sources" });
    await expect(rail).not.toBeInViewport();
    const sources = page.getByRole("button", { name: "Answer sources" });
    await sources.press("Enter");
    await expect(rail).toBeInViewport();
    await expect(rail.getByRole("button", { name: "Close" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(sources).toBeFocused();
    await expect(page.locator("#answer-sources")).toBeHidden();

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/app");
    await noHorizontalScroll(page);
    const menu = page.getByRole("button", { name: "Open menu" }).first();
    await menu.press("Enter");
    const side = page.getByRole("complementary", { name: "Sahay" });
    await expect(side).toBeInViewport();
    await expect(side.getByRole("button", { name: "Close menu" })).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(menu).toBeFocused();
    await expect(page.locator("#sahay-sidebar")).not.toBeInViewport();
  });

  test("Health keeps the latest selected family record when requests finish out of order", async ({ page }) => {
    await page.goto("/app");
    const health = page.locator("nav.nav").getByRole("tab", { name: "Health" });
    await health.click();
    const self = page.getByRole("tab", { name: "Me", exact: true });
    const father = page.getByRole("tab", { name: /Venkat/ });
    await expect(self).toBeVisible();
    let release = () => {};
    const held = new Promise<void>((resolve) => { release = resolve; });
    await page.route("**/v1/health/overview?member=father", async (route) => { await held; await route.continue(); });
    const pending = page.waitForRequest("**/v1/health/overview?member=father");
    await father.click();
    await pending;
    const refreshed = page.waitForResponse((response) => response.url().endsWith("/v1/health/overview"));
    await self.click();
    await refreshed;
    const ownMedicine = page.getByRole("cell", { name: "Shelcal 500" });
    await expect(ownMedicine).toBeVisible();
    const delayed = page.waitForResponse("**/v1/health/overview?member=father");
    release();
    await (await delayed).finished();
    await expect(self).toHaveAttribute("aria-selected", "true");
    await expect(ownMedicine).toBeVisible();
    await expect(page.getByRole("cell", { name: "Ecosprin 75" })).toHaveCount(0);
  });

  test("Health reports download errors and removes erased chat from the screen", async ({ page }) => {
    const errors = watchErrors(page);
    await page.goto("/app");
    await page.getByRole("textbox", { name: "Message" }).fill("Where is my order ORD-1042?");
    await page.getByRole("button", { name: "Send" }).click();
    await expect(page.locator(".entry-a .answer")).toContainText("ORD-1042");
    const nav = page.locator("nav.nav");
    await nav.getByRole("tab", { name: "Health" }).click();
    await page.route("**/v1/me/data", (route) => route.fulfill({ status: 409, json: { detail: "Please retry the export." } }));
    await page.getByRole("button", { name: "Download my data" }).click();
    await expect(page.getByRole("alert").filter({ hasText: "Please retry the export." })).toBeVisible();
    const erase = page.getByRole("button", { name: "Erase chat history" });
    await erase.click();
    await erase.click();
    await expect(page.getByRole("status").filter({ hasText: /Erased .* conversation/ })).toBeVisible();
    await nav.getByRole("tab", { name: "Chat" }).click();
    await expect(page.locator(".entry-a")).toHaveCount(0);
    expect(errors).toEqual([]);
  });

  test("app follows the home theme, even when the OS is in dark mode", async ({ page }) => {
    await page.emulateMedia({ colorScheme: "dark" });
    await page.goto("/app");
    const bg = await page.evaluate(() => getComputedStyle(document.querySelector(".main")!).backgroundColor);
    const [r, g, b] = bg.match(/\d+/g)!.map(Number);
    expect((r + g + b) / 3).toBeGreaterThan(200);
  });
});

test.describe("accessibility of the public pages", () => {
  for (const path of ["/", "/platform", "/solutions", "/agents", "/demo", "/demos", "/integrations", "/analytics", "/console", "/architecture", "/security", "/developers", "/login", "/signup"]) {
    test(`no serious or critical axe findings on ${path}`, async ({ page }) => {
      const { default: AxeBuilder } = await import("@axe-core/playwright");
      for (const width of [390, 1440]) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(path);
        await page.waitForTimeout(1200); // let reveal animations settle before measuring contrast
        const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
        const bad = result.violations.filter((v) => v.impact === "serious" || v.impact === "critical")
          .map((v) => `${width}px ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).slice(0, 4).join(" | ")}`);
        expect(bad).toEqual([]);
      }
    });
  }
});
