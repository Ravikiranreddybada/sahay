import { expect, test, type Page } from "@playwright/test";

/** The guided demo of each organisation, from the first question to the numbers, on a wide and on a narrow screen. */
const SHOTS = process.env.SHOTS_DIR ?? "test-results/walk";
const log = (page: Page) => page.getByRole("log", { name: "Conversation" });
const report = (page: Page) => page.getByRole("article");

type Path = { org: string; ask: RegExp; act: (page: Page) => Promise<void>; report: (page: Page) => Promise<void> };
const PATHS: Path[] = [
  {
    org: "sunrise", ask: /17:00 to 19:00/,
    act: async (page) => {
      await log(page).getByRole("button", { name: "Book S-201" }).click({ timeout: 30_000 });
      await page.getByRole("group", { name: "Confirmation needed" }).getByRole("button", { name: "Yes, go ahead" }).click();
      await expect(log(page)).toContainText(/booked/i, { timeout: 30_000 });
    },
    report: async (page) => { await expect(report(page)).toContainText("Ishaan Varma"); },
  },
  {
    org: "greenleaf", ask: /Glycomet|Metformin/i,
    act: async (page) => { await expect(log(page)).toContainText("Aarav", { timeout: 30_000 }); },
    report: async (page) => {
      await page.getByLabel("Language").selectOption("hi");
      await expect(report(page)).toHaveAttribute("lang", "hi");
    },
  },
  {
    org: "bluebell", ask: /fast/i,
    act: async (page) => { await expect(log(page)).toContainText(/HbA1c/i, { timeout: 30_000 }); },
    report: async (page) => {
      const before = await report(page).innerText();
      await page.getByLabel("Reader").selectOption("doctor");
      await expect.poll(() => report(page).innerText()).not.toBe(before);
    },
  },
  {
    org: "harborline", ask: /document|bill/i,
    act: async (page) => { await expect(log(page)).toContainText("CLM-55020", { timeout: 30_000 }); },
    report: async (page) => {
      await page.getByLabel("Demo patient").selectOption({ label: "Rahul" });
      await expect(report(page)).toContainText("Rahul");
    },
  },
];

async function open(page: Page, go: () => Promise<unknown>) {
  const answer = page.waitForResponse((r) => r.url().endsWith("/v1/me/disclaimer") && r.request().method() === "GET" && r.ok());
  await go();
  const notice = (await (await answer).json()) as { required: boolean; accepted: boolean };
  if (notice.required && !notice.accepted) await page.getByRole("button", { name: "I accept" }).click();
}

for (const [size, width] of [["wide", 1440], ["narrow", 390]] as const) {
  for (const path of PATHS) {
    test(`the guided demo of ${path.org} works from start to end, ${size}`, async ({ page }) => {
      const problems: string[] = [];
      page.on("console", (m) => { if (m.type() === "error") problems.push(m.text()); });
      page.on("pageerror", (e) => problems.push(e.message));
      await page.setViewportSize({ width, height: 900 });
      const next = () => page.getByRole("navigation", { name: "Guided demo" }).getByRole("link", { name: /^Next:/ }).click();
      const fits = async (name: string) => {
        expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), name).toBeLessThanOrEqual(1);
        await page.screenshot({ path: `${SHOTS}/${path.org}-${size}-${name}.png`, fullPage: true });
      };

      await open(page, () => page.goto("/demo"));
      const { walkFor } = await import("../lib/walk");
      await open(page, () => page.goto(walkFor(path.org)[0].href));
      await expect(log(page)).toContainText(path.ask, { timeout: 30_000 });
      await fits("1-ask");
      await next();
      await path.act(page);
      await fits("2-act");
      await next();
      await expect(report(page)).toBeVisible({ timeout: 30_000 });
      await path.report(page);
      await fits("3-report");
      await next();
      await expect(page.getByText("No key is needed here.")).toBeVisible();
      await expect(page.locator("input[type=password], textarea")).toHaveCount(0);
      await fits("4-connections");
      await next();
      await expect(page.getByRole("heading", { name: "Messages each day" })).toBeVisible();
      await fits("5-analytics");
      expect(problems).toEqual([]);
    });
  }
}
