import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";

/** The standard report: one format, four organisations, on the screen, on a phone and on A4 paper. */
const OUT = process.env.SHOTS_DIR ?? "test-results/report-format";
mkdirSync(OUT, { recursive: true });
const sheet = (page: Page) => page.getByRole("article");
const LOGO = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", "base64");

async function reports(page: Page, org: string) {
  await page.goto(`/console?org=${org}&view=reports`);
  await expect(sheet(page)).toBeVisible({ timeout: 60_000 });
}
const pdf = (page: Page, name: string) => page.pdf({ path: `${OUT}/${name}.pdf`, preferCSSPageSize: true, printBackground: false });

for (const [org, patient, name, heading] of [
  ["sunrise", "Ananya", "Ananya Rao", "Prescribed by"], ["greenleaf", "Ananya", "Ananya Rao", "Vaccine"],
  ["bluebell", "Ananya", "Ananya Rao", "Reference range"], ["harborline", "Rahul", "Rahul", "Claim no."],
] as const) {
  test(`the report of ${org} has the standard format`, async ({ page }) => {
    await reports(page, org);
    await page.getByLabel("Demo patient").selectOption({ label: patient });
    await expect(sheet(page)).toContainText(name);
    for (const fixed of ["Report no.", "SAMPLE", "Date of birth", "Synthetic demo data", "Signature and date", "Sources:", "End of report"]) {
      await expect(sheet(page)).toContainText(fixed);
    }
    await expect(sheet(page).getByRole("columnheader", { name: heading }).first()).toBeVisible();
    await sheet(page).screenshot({ path: `${OUT}/${org}.png` });
    const paper = (await pdf(page, org)).toString("latin1");
    expect(paper.match(/\/Type\s*\/Page\b/g), "the sign-off stays on the first page").toHaveLength(1);
    await page.setViewportSize({ width: 390, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(1);
    await sheet(page).screenshot({ path: `${OUT}/${org}-phone.png` });
    const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => `${v.id}: ${v.nodes[0].target}`)).toEqual([]);
  });
}

test("an organisation adds its letterhead, sees it at once, and it stays", async ({ page }) => {
  await reports(page, "sunrise");
  await page.getByText("Letterhead and sign-off").click();
  await page.getByLabel("Address").fill("12 Lake Road, Bangalore 560001");
  await page.getByLabel("Phone").fill("080 5550 0100");
  await page.getByLabel("E-mail").fill("care@sunrise.example");
  await page.getByLabel("Who signs").fill("Dr. Example Name");
  await page.getByLabel("Title and degree").fill("MD, General Medicine");
  await expect(sheet(page)).toContainText("12 Lake Road, Bangalore 560001"); // before it is saved
  await page.getByLabel("Add a logo").setInputFiles({ name: "note.txt", mimeType: "text/plain", buffer: Buffer.from("no") });
  await expect(page.getByRole("main").getByRole("alert")).toContainText("PNG, JPEG or WebP");
  await page.getByLabel("Add a logo").setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: LOGO });
  await expect(sheet(page).locator("header img")).toBeAttached();
  await page.getByRole("button", { name: "Remove", exact: true }).click();
  await page.getByRole("button", { name: "Save the letterhead" }).click();
  await expect(page.getByText("Saved. Each report uses it.")).toBeVisible();
  await page.screenshot({ path: `${OUT}/letterhead.png`, fullPage: true });
  await page.reload();
  await expect(sheet(page)).toContainText("Dr. Example Name", { timeout: 60_000 });

  // Every section for a doctor, in both languages: more than one page of A4.
  const boxes = page.getByRole("checkbox");
  for (let i = 0; i < await boxes.count(); i++) if (!(await boxes.nth(i).isChecked())) await boxes.nth(i).click();
  await page.getByLabel("Reader").selectOption("doctor");
  await expect(sheet(page)).toContainText("Next step");
  await expect(sheet(page)).toContainText("Contains");
  await pdf(page, "sunrise-full-en");
  await page.getByLabel("Language").selectOption("hi");
  await expect(sheet(page)).toHaveAttribute("lang", "hi");
  await expect(sheet(page)).toContainText("जन्म तिथि");
  await pdf(page, "sunrise-full-hi");
});
