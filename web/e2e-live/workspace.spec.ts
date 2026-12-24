import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { resolve } from "node:path";

/** One hospital from its first invitation to a patient's answer, then a second one that must see nothing of it. */
const SHOTS = process.env.SHOTS_DIR ?? "test-results/live-shots";
const PEM = process.env.SAHAY_TEST_FHIR_PEM!;
const nav = (page: Page, name: string) => page.getByRole("navigation", { name: "Console" }).getByRole("button", { name, exact: true }).click();

function newClient(name: string, email: string): string {
  const out = execFileSync(process.env.PW_PYTHON!, ["-m", "sahay.tenancy.create_org", "--name", name, "--kind", "hospital", "--city", "Pune",
    "--owner-email", email, "--owner-name", "First Owner"], { cwd: resolve(process.cwd(), "../backend"), encoding: "utf8" });
  return /owner link: \S+(\/join#\S+)/.exec(out)![1];
}

async function join(page: Page, link: string, email: string) {
  await page.goto(link);
  await page.getByRole("button", { name: "Accept the invitation" }).click();
  await page.getByLabel("E-mail").fill(email);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Every page: no serious accessibility fault, no sideways scroll, and a picture on both sizes. */
async function check(page: Page, name: string) {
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

test("a hospital sets itself up, and its patient gets answers from its records", async ({ page, browser }) => {
  const problems: string[] = [];
  page.on("pageerror", (e) => problems.push(e.message));

  await page.goto("/demo"); // a live server has no demo
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  await check(page, "sign-in");

  await join(page, newClient("City Hospital", "owner@city.test"), "other@city.test");
  await expect(page.getByRole("main").getByRole("alert")).toBeVisible(); // the wrong address cannot use the link
  expect(page.url()).not.toContain("#");
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/workspace$/);
  await page.goto("/join"); // the link is kept in this tab until it works
  await page.getByRole("button", { name: "Accept the invitation" }).click();
  await page.getByLabel("E-mail").fill("owner@city.test");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText("0 attached to a hospital record.")).toBeVisible();
  await check(page, "overview");

  // A service that refuses the key is saved but cannot be switched on.
  await nav(page, "Connections");
  await page.getByRole("button", { name: "Connect openFDA" }).click();
  await page.getByLabel("Key (optional)").fill("wrong-key-1234");
  await page.getByRole("button", { name: "Save and test" }).click();
  const fda = page.getByRole("group", { name: "openFDA" });
  await expect(fda).toContainText("Test failed");
  await expect(fda.getByRole("button", { name: "Switch on" })).toBeDisabled();
  await expect(page.locator("body")).not.toContainText("wrong-key-1234");
  await fda.getByRole("button", { name: /^Delete/ }).click();
  await fda.getByRole("button", { name: "Yes, delete" }).click();
  await expect(fda).toHaveCount(0);

  await page.getByRole("button", { name: "Connect Hospital record system (FHIR R4)" }).click();
  await page.getByLabel("FHIR address").fill("https://records.test/r4");
  await page.getByLabel("Token address").fill("https://sign-in.test/token");
  await page.getByLabel("Client ID").fill("sahay");
  await expect(page.getByRole("button", { name: "Save and test" })).toBeDisabled();
  await page.getByLabel("Key ID").fill("k1");
  await page.getByLabel("Or load the key from a file").setInputFiles({ name: "empty.pem", mimeType: "text/plain", buffer: Buffer.from("two words") });
  await expect(page.getByText("There is no key in this file.")).toBeVisible();
  await page.getByLabel("Or load the key from a file").setInputFiles({ name: "hospital.pem", mimeType: "text/plain", buffer: Buffer.from(`Bag\n${PEM}`) });
  await expect(page.getByLabel("Private key (PEM)")).toHaveValue(PEM.trim());
  await page.getByRole("button", { name: "Save and test" }).click();
  const records = page.getByRole("group", { name: "Hospital record system (FHIR R4)" });
  await records.getByRole("button", { name: "Switch on" }).click();
  await expect(records).toContainText("On");
  await expect(records).toContainText("The key is saved.");
  await expect(page.locator("body")).not.toContainText("BEGIN PRIVATE KEY");
  await check(page, "connections");

  await nav(page, "Documents");
  await page.getByLabel("Title").fill("Visiting hours");
  await page.getByLabel("Text").fill("# Visiting hours\n\nVisitors are welcome each day from 16:00 to 18:30. Two visitors at a time.");
  await page.getByRole("button", { name: "Save as a draft" }).click();
  await page.getByRole("button", { name: "Approve Visiting hours" }).click();
  await expect(page.getByText("Approved. Answers can use it now.")).toBeVisible();
  await page.getByLabel("Test a question").fill("visiting hours");
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByText(/Keyword rank/)).toBeVisible();
  await check(page, "documents");

  await nav(page, "Brand");
  await page.getByRole("radio", { name: "blue" }).check();
  await page.getByLabel("Greeting").fill("Welcome to City Hospital.");
  await page.getByRole("button", { name: "Save the brand" }).click();
  await expect(page.getByText("Saved. The assistant uses it now.")).toBeVisible();

  // Two records have the same name. The number and a person decide.
  await nav(page, "Patients");
  await page.getByLabel("Hospital number of the patient").fill("MRN-1");
  await page.getByRole("button", { name: "Find", exact: true }).click();
  await expect(page.getByLabel("Records found")).toContainText("1960-02-03");
  await page.getByRole("button", { name: "This is the right person. Add" }).click();
  await page.getByRole("button", { name: "Invite Suresh Iyer" }).click();
  await page.getByLabel("E-mail of Suresh Iyer").fill("suresh@home.test");
  await page.getByRole("button", { name: "Make the link" }).click();
  const patientLink = await page.getByRole("textbox", { name: "Invitation link" }).inputValue();
  await check(page, "patients");
  await page.getByRole("button", { name: "Done" }).click();

  await nav(page, "Reports");
  await expect(page.getByRole("article")).toHaveCount(0); // a report reads the hospital only when a person asks
  await page.getByRole("button", { name: "Make the report" }).click();
  await expect(page.getByRole("article")).toContainText("Suresh Iyer");
  await expect(page.getByRole("article")).toContainText("Read from:");
  await expect(page.getByRole("article")).toContainText(/CH-\d{8}-[0-9A-F]{8}/);
  await expect(page.getByRole("article")).toContainText("3 Feb 1960");
  await page.getByText("Letterhead and sign-off").click();
  await page.getByLabel("Address").fill("1 Test Road, Pune");
  await page.getByRole("button", { name: "Save the letterhead" }).click();
  await expect(page.getByText("Saved. Each report uses it.")).toBeVisible();
  await expect(page.getByRole("article")).toContainText("1 Test Road, Pune");
  await expect(page.getByRole("article")).not.toContainText("Synthetic");
  await page.getByLabel("Reader").selectOption("doctor");
  await expect(page.getByText("The choices changed.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Print or save as PDF" })).toBeDisabled();
  await page.getByRole("button", { name: "Save the report" }).click();
  await expect(page.getByText("Saved. The next report uses it.")).toBeVisible();
  await page.getByRole("button", { name: "Make the report" }).click();
  await expect(page.getByRole("article")).toContainText("Contains");
  await page.pdf({ path: `${SHOTS}/report.pdf`, preferCSSPageSize: true });
  await check(page, "reports");

  await nav(page, "People");
  await page.getByLabel("Name").fill("Nurse Rao");
  await page.getByLabel("E-mail").fill("nurse@city.test");
  await page.getByRole("button", { name: "Make the invitation link" }).click();
  const staffLink = await page.getByRole("textbox", { name: "Invitation link" }).inputValue();
  await check(page, "people");

  // The patient, in another browser.
  const patient = await (await browser.newContext()).newPage();
  await join(patient, new URL(patientLink).pathname + new URL(patientLink).hash, "suresh@home.test");
  const log = patient.getByRole("log", { name: "Conversation" });
  await expect(log).toContainText("Welcome to City Hospital.", { timeout: 60_000 });
  await expect(patient.getByRole("navigation", { name: "Console" })).toHaveCount(0);
  const ask = async (text: string) => {
    await patient.getByRole("textbox", { name: "Message City Hospital" }).fill(text);
    await patient.getByRole("button", { name: "Send" }).click();
    const notice = patient.getByRole("button", { name: "I accept" });
    if (await notice.isVisible().catch(() => false)) await notice.click();
  };
  await ask("What medicines am I taking?");
  await expect(log).toContainText("Plavix", { timeout: 30_000 });
  await ask("What are the visiting hours?");
  await expect(log).toContainText("16:00 to 18:30", { timeout: 30_000 });
  await expect(log).toContainText("From: Visiting hours");
  await expect(log).not.toContainText("#visiting-hours");
  await ask("Please refill Plavix 75 mg tablet");
  await patient.getByRole("button", { name: "Yes, go ahead" }).click({ timeout: 30_000 });
  await expect(patient.getByRole("button", { name: "Yes, go ahead" })).toHaveCount(0);
  await ask("I have severe chest pain");
  await expect(log).toContainText("112", { timeout: 30_000 });
  await check(patient, "patient");

  // Staff do the daily work and cannot open keys or people.
  const nurse = await (await browser.newContext()).newPage();
  await join(nurse, new URL(staffLink).pathname + new URL(staffLink).hash, "nurse@city.test");
  await expect(nurse.getByRole("heading", { name: "Overview" })).toBeVisible({ timeout: 60_000 });
  for (const hidden of ["Connections", "People", "Usage", "Brand"]) await expect(nurse.getByRole("button", { name: hidden, exact: true })).toHaveCount(0);
  await nav(nurse, "Requests");
  const refill = nurse.getByRole("list", { name: "Refill requests" }).getByRole("listitem");
  await expect(refill).toContainText("Suresh Iyer");
  await nurse.getByRole("button", { name: /^Supplied/ }).click();
  await expect(refill).toContainText("supplied");
  await check(nurse, "requests");

  await page.setViewportSize({ width: 390, height: 900 });
  await nav(page, "Usage"); // on a phone the menu moves to the open page
  await expect(page.getByRole("navigation", { name: "Console" }).getByRole("button", { name: "Usage" })).toBeInViewport({ ratio: 1 });
  await nav(page, "Overview");
  await expect(page.getByRole("navigation", { name: "Console" }).getByRole("button", { name: "Overview" })).toBeInViewport({ ratio: 1 });
  await page.setViewportSize({ width: 1440, height: 900 });
  await nav(page, "Usage");
  await expect(page.getByText("Your limits")).toBeVisible();
  await check(page, "usage");
  await nav(page, "Analytics");
  await expect(page.getByRole("heading", { name: "Messages each day" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sample data" })).toHaveCount(0);

  // Another hospital on the same server.
  const second = await (await browser.newContext()).newPage();
  await join(second, newClient("Lake Hospital", "owner@lake.test"), "owner@lake.test");
  await expect(second.getByText("0 approved, 0 waiting.")).toBeVisible({ timeout: 60_000 });
  await nav(second, "Patients");
  await expect(second.getByText("No patients yet.")).toBeVisible();
  await nav(second, "Requests");
  await expect(second.getByText("No refill requests.")).toBeVisible();
  await expect(second.locator("body")).not.toContainText("Suresh");
  expect(problems).toEqual([]);
});
