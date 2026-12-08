import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { mkdir, writeFile } from "node:fs/promises";
import { resolve } from "node:path";

const breakpoints = [375, 768, 1440];

test("test_fe4_accessibility_has_no_serious_or_critical_violations", async ({ page }) => {
  await page.goto("/app");
  const findings = [];
  for (const width of breakpoints) {
    await page.setViewportSize({ width, height: 900 });
    await page.screenshot({ path: `test-results/visual-${width}.png`, fullPage: true, mask: [page.locator(".me"), page.locator(".pad-title"), page.locator(".pad-thread"), page.locator(".blank-note")], maskColor: "#30363a" });
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
    const marginLeft = await page.locator(".margin").evaluate((element) => element.getBoundingClientRect().left);
    expect(overflow, `horizontal overflow at ${width}px`).toBe(false);
    if (width < 1240) expect(marginLeft, `closed details drawer at ${width}px`).toBeGreaterThanOrEqual(width - 1);
    const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    findings.push(...result.violations.map((violation) => ({ width, id: violation.id, impact: violation.impact, description: violation.description,
      nodes: violation.nodes.map((node) => ({ target: node.target, summary: node.failureSummary })) })));
  }
  const reportDir = resolve("test-results");
  await mkdir(reportDir, { recursive: true });
  await writeFile(resolve(reportDir, "axe-report.json"), JSON.stringify({ breakpoints, findings }, null, 2));
  expect(findings.filter((finding) => finding.impact === "serious" || finding.impact === "critical"), "axe serious/critical report").toEqual([]);
});

test("test_fe4_keyboard_order_reaches_message_and_send", async ({ page }) => {
  await page.goto("/app");
  const message = page.getByRole("textbox", { name: "Message" });
  const send = page.getByRole("button", { name: "Send" });
  await message.fill("keyboard navigation check");
  await message.focus();
  for (let i = 0; i < 5 && !(await send.evaluate((element) => document.activeElement === element)); i++) {
    await page.keyboard.press("Tab");
  }
  await expect(send).toBeFocused();
});
