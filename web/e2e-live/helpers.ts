import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

/** Shared by the tests of the live workspace. */
export const SHOTS = process.env.SHOTS_DIR ?? "test-results/live-shots";
export const PEM = process.env.SAHAY_TEST_FHIR_PEM!;
export const nav = (page: Page, name: string) => page.getByRole("navigation", { name: "Console" }).getByRole("button", { name, exact: true }).click();

export function newClient(name: string, email: string): string {
  const out = execFileSync(process.env.PW_PYTHON!, ["-m", "sahay.tenancy.create_org", "--name", name, "--kind", "hospital", "--city", "Pune",
    "--owner-email", email, "--owner-name", "First Owner"], { cwd: resolve(process.cwd(), "../backend"), encoding: "utf8" });
  return /owner link: \S+(\/join#\S+)/.exec(out)![1];
}

export async function join(page: Page, link: string, email: string) {
  await page.goto(link);
  await page.getByRole("button", { name: "Accept the invitation" }).click();
  await page.getByLabel("E-mail").fill(email);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Every page: no serious accessibility fault, no sideways scroll, and a picture on both sizes. */
export async function check(page: Page, name: string) {
  for (const [size, width] of [["wide", 1440], ["narrow", 390]] as const) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), `${name} ${size}`).toBeLessThanOrEqual(1);
    // Colours are measured after a button has finished its colour change.
    await page.evaluate(() => Promise.all(document.getAnimations().filter((a) => a instanceof CSSTransition).map((a) => a.finished.catch(() => undefined))));
    const { violations } = await new AxeBuilder({ page }).setLegacyMode().withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
    expect(violations.filter((v) => v.impact === "serious" || v.impact === "critical").map((v) => `${v.id}: ${v.nodes[0].target}`), `${name} ${size}`).toEqual([]);
    await page.screenshot({ path: `${SHOTS}/${name}-${size}.png`, fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}
