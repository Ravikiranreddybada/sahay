import { expect, test, type Browser, type Page } from "@playwright/test";
import { createHmac } from "node:crypto";
import { readFileSync } from "node:fs";
import { check, join, nav, newClient, PEM } from "../e2e-live/helpers";

/** What leaves Sahay and what comes back: e-mail, a report link, work reports, a webhook, staff apps and the website chat. */
type Seen = { mails: { to: string[]; subject: string; text: string }[]; hooks: Record<string, string>[]; sent: { to: string[]; body: string }[] };
const outside = async (page: Page, due = false): Promise<Seen> => (await page.request.post(`${process.env.OUTSIDE_URL}/__outside/work?due=${due}`)).json();
const linkIn = (seen: Seen, to: string) => /https?:\/\/\S+/.exec(seen.mails.filter((m) => m.to[0] === to).at(-1)!.text)![0];
const path = (link: string) => new URL(link).pathname + new URL(link).search + new URL(link).hash;
const fresh = async (browser: Browser) => (await browser.newContext()).newPage();

test("a hospital connects its outside world", async ({ page, browser, baseURL }) => {
  const problems: string[] = [];
  const watch = (p: Page) => p.on("pageerror", (e) => problems.push(e.message));
  watch(page);
  await join(page, newClient("City Hospital", "owner@city.test"), "owner@city.test");
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible({ timeout: 60_000 });

  await test.step("an invitation goes out by e-mail", async () => {
    await nav(page, "People");
    await page.getByLabel("Name").fill("Nurse Rao");
    await page.getByRole("textbox", { name: /^E-mail/ }).fill("nurse@city.test");
    await page.getByRole("button", { name: "Send the invitation" }).click();
    await expect(page.getByRole("heading", { name: "The e-mail to nurse@city.test is on its way" })).toBeVisible();
    await check(page, "people-mail");
  });
  const nurse = await fresh(browser);
  watch(nurse);
  await join(nurse, path(linkIn(await outside(page), "nurse@city.test")), "nurse@city.test");
  await expect(nurse.getByRole("heading", { name: "Overview" })).toBeVisible({ timeout: 60_000 });

  await test.step("a document, for the website chat", async () => {
    await nav(page, "Documents");
    await page.getByLabel("Title").fill("Visiting hours");
    await page.getByLabel("Text").fill("# Visiting hours\n\nVisitors are welcome each day from 16:00 to 18:30. Two visitors at a time.");
    await page.getByRole("button", { name: "Save as a draft" }).click();
    await page.getByRole("button", { name: "Approve Visiting hours" }).click();
    await expect(page.getByText("Approved. Answers can use it now.")).toBeVisible();
  });

  await test.step("the website chat opens on the client's website and nowhere else", async () => {
    await nav(page, "Website chat");
    await page.getByLabel("The chat is on").check();
    await expect(page.getByRole("button", { name: "Save", exact: true })).toBeDisabled(); // on, but no website yet
    await page.getByLabel("Your websites").fill("https://www.city.test");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByText("Saved. The chat is on.")).toBeVisible();
    const code = await page.getByLabel("Add this line before the end of the page").inputValue();
    expect(code).toContain(`${baseURL}/widget.js`);
    await check(page, "website");

    const visitor = await fresh(browser);
    watch(visitor);
    const site = (body: string) => ({ contentType: "text/html", body: `<!doctype html><html lang="en"><title>Hospital</title><body><h1>City Hospital</h1>${body}</body></html>` });
    for (const host of ["www.city.test", "copy.test"]) await visitor.route(`https://${host}/`, (r) => r.fulfill(site(code)));
    await visitor.goto("https://www.city.test/");
    expect(visitor.frames()).toHaveLength(1); // nothing is loaded before the visitor asks
    await visitor.getByRole("button", { name: "Ask a question" }).click();
    const chat = visitor.frameLocator("#sahay-chat iframe");
    await expect(chat.getByRole("heading", { name: "City Hospital" })).toBeVisible({ timeout: 60_000 });
    const ask = async (text: string) => { await chat.getByLabel("Your question").fill(text); await chat.getByRole("button", { name: "Ask" }).click(); };
    await ask("What are the visiting hours?");
    await expect(chat.getByRole("log")).toContainText("16:00 to 18:30");
    await expect(chat.getByRole("log")).toContainText("From: Visiting hours");
    await expect(chat.getByRole("log")).not.toContainText("[doc-");
    await ask("My father has chest pain");
    await expect(chat.locator("[data-emergency]")).toContainText("112");
    await check(visitor, "website-chat");
    await visitor.getByRole("button", { name: "Close the chat" }).focus();
    await visitor.keyboard.press("Escape");
    await expect(visitor.locator("#sahay-chat iframe")).toBeHidden();

    await visitor.goto("https://copy.test/");
    await visitor.getByRole("button", { name: "Ask a question" }).click();
    await visitor.waitForTimeout(2000);
    await expect(chat.getByRole("heading", { name: "City Hospital" })).toHaveCount(0);
  });

  await test.step("a patient record", async () => {
    await nav(page, "Connections");
    await page.getByRole("button", { name: "Connect Hospital record system (FHIR R4)" }).click();
    await page.getByLabel("FHIR address").fill("https://records.test/r4");
    await page.getByLabel("Token address").fill("https://sign-in.test/token");
    await page.getByLabel("Client ID").fill("sahay");
    await page.getByLabel("Key ID").fill("k1");
    await page.getByLabel("Private key (PEM)").fill(PEM);
    await page.getByRole("button", { name: "Save and test" }).click();
    await page.getByRole("group", { name: "Hospital record system (FHIR R4)" }).getByRole("button", { name: "Switch on" }).click();
    await nav(page, "Patients");
    await page.getByLabel("Hospital number of the patient").fill("MRN-1");
    await page.getByRole("button", { name: "Find", exact: true }).click();
    await page.getByRole("button", { name: "This is the right person. Add" }).click();
    await page.getByRole("button", { name: "Invite Suresh Iyer" }).click();
    await page.getByLabel("E-mail of Suresh Iyer").fill("suresh@home.test");
    await page.getByRole("button", { name: "Send the invitation" }).click();
    await expect(page.getByRole("heading", { name: "The e-mail to suresh@home.test is on its way" })).toBeVisible();
  });
  const invited = path(linkIn(await outside(page), "suresh@home.test"));

  await test.step("a report goes out as a link and opens with the birth date", async () => {
    await nav(page, "Reports");
    await page.getByText("Send as a link").click();
    await page.getByLabel("E-mail of the person").fill("suresh@home.test");
    await page.getByRole("button", { name: "Check and send" }).click();
    await page.getByRole("button", { name: "Yes, send it" }).click();
    await expect(page.getByRole("list", { name: "Links that still work" })).toContainText("not opened yet");
    await check(page, "report-link");
    const seen = await outside(page);
    const mail = seen.mails.at(-1)!;
    expect(mail.text + mail.subject).not.toMatch(/Suresh|Plavix/);
    const reader = await fresh(browser);
    watch(reader);
    await reader.goto(path(linkIn(seen, "suresh@home.test")));
    await reader.getByLabel("Birth date").fill("1960-02-04");
    await reader.getByRole("button", { name: "Open the report" }).click();
    await expect(reader.getByRole("main").getByRole("alert")).toBeVisible();
    await check(reader, "open-report");
    await reader.getByLabel("Birth date").fill("1960-02-03");
    await reader.getByRole("button", { name: "Open the report" }).click();
    await expect(reader.getByRole("article")).toContainText("Suresh Iyer");
    await check(reader, "opened-report");
  });

  await test.step("a webhook is added and tested", async () => {
    await nav(page, "Connections");
    await page.getByLabel("Address of your system").fill("https://hooks.city.test/sahay");
    await page.getByRole("button", { name: "Add", exact: true }).click();
  });
  const secret = await page.getByRole("textbox", { name: "Signing secret" }).inputValue();
  await check(page, "webhook-secret");
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByRole("textbox", { name: "Signing secret" })).toHaveCount(0);
  await page.getByRole("button", { name: "Send a test" }).click();
  await expect(page.getByText("The address took the test message.")).toBeVisible();

  await test.step("a patient's request reaches the staff and the client's system", async () => {
    await nav(nurse, "Requests");
    await nurse.getByLabel("E-mail me about").selectOption("all");
    await expect(nurse.getByText("You get an e-mail about each request.")).toBeVisible();
    await check(nurse, "requests-alerts");
    const patient = await fresh(browser);
    watch(patient);
    await join(patient, invited, "suresh@home.test");
    const log = patient.getByRole("log", { name: "Conversation" });
    await expect(log).toBeVisible({ timeout: 60_000 });
    await patient.waitForTimeout(1100); // an alert is for a request after the choice, to the second
    await patient.getByRole("textbox", { name: "Message City Hospital" }).fill("Please refill Plavix 75 mg tablet");
    await patient.getByRole("button", { name: "Send" }).click();
    const accept = patient.getByRole("button", { name: "I accept" }), yes = patient.getByRole("button", { name: "Yes, go ahead" });
    await expect(accept.or(yes)).toBeVisible();
    if (await accept.isVisible()) await accept.click();
    await yes.click();
    await expect(log).toContainText("is recorded");
    const { hooks, mails } = await outside(page);
    const real = hooks.find((h) => h.body.includes("refill.requested"))!;
    expect(real.body).not.toMatch(/Suresh|Plavix/);
    const expected = createHmac("sha256", Buffer.from(secret.replace("whsec_", ""), "base64")).update(`${real["webhook-id"]}.${real["webhook-timestamp"]}.${real.body}`).digest("base64");
    expect(real["webhook-signature"]).toBe(`v1,${expected}`);
    const alert = mails.filter((m) => m.to[0] === "nurse@city.test").at(-1)!;
    expect(alert.subject).toMatch(/refill/i);
    expect(alert.text + alert.subject).not.toMatch(/Suresh|Plavix/);
    expect(linkIn({ hooks, mails, sent: [] }, "nurse@city.test")).toContain("/workspace");
  });

  await test.step("a work report: numbers, file, schedule and e-mail", async () => {
    await nav(page, "Work reports");
    await expect(page.getByText("No report yet.")).toBeVisible();
    await page.getByRole("button", { name: "Report the last week" }).click();
    await expect(page.getByRole("article")).toContainText("City Hospital");
    const file = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download the numbers (CSV)" }).click();
    expect(readFileSync(await (await file).path(), "utf8")).toContain("City Hospital");
    await page.getByRole("button", { name: "Save the schedule" }).click();
    await expect(page.getByRole("list", { name: "Your schedules" })).toContainText("Every week");
    await check(page, "work-report");
    await page.emulateMedia({ media: "print" });
    await expect(page.getByRole("button", { name: "Save the schedule" })).toBeHidden();
    await expect(page.getByRole("article")).toBeVisible();
    await page.emulateMedia({ media: "screen" });
    const before = (await outside(page)).mails.length;
    const after = (await outside(page, true)).mails;
    expect(after.length).toBe(before + 1);
    await page.goto(path(linkIn({ mails: after, hooks: [], sent: [] }, "owner@city.test")));
    await expect(page.getByRole("heading", { name: "Work reports" })).toBeVisible({ timeout: 60_000 });
  });

  await test.step("the owner connects the model, Gmail and Slack", async () => {
    await nav(page, "Connections");
    const connect = async (name: string, fill: () => Promise<void>) => {
      await page.getByRole("button", { name: `Connect ${name}` }).click();
      await fill();
      if (name === "Gmail") await check(page, "connect-gmail");
      await page.getByRole("button", { name: "Save and test" }).click();
      const saved = page.getByRole("group", { name });
      await saved.getByRole("button", { name: "Switch on" }).click();
      await expect(saved.getByRole("button", { name: "Switch off" })).toBeVisible();
    };
    await connect("Google Gemini", () => page.locator("input[type=password]").fill("AIza-good-key-of-client-one-1111"));
    const app = async () => { await page.getByLabel("Client ID").fill("client-1"); await page.locator("input[type=password]").fill("app-secret-value-0001"); };
    await connect("Gmail", async () => { await app(); await page.getByRole("form", { name: "Connect Gmail" }).getByRole("combobox").selectOption("write"); });
    await connect("Slack", app);
    await expect(page.getByText("Slack is on. Staff can sign in to it under Apps.")).toBeVisible();
    await expect(page.locator("body")).not.toContainText("app-secret-value-0001");
    await check(page, "connections-apps");
  });

  await test.step("the nurse signs in, asks, and approves one message", async () => {
    // Google and Slack ask the person and send them back with a code.
    for (const host of ["accounts.google.com", "slack.com"]) await nurse.route(`https://${host}/**`, (r) => {
      const state = new URL(r.request().url()).searchParams.get("state");
      return r.fulfill({ contentType: "text/html", body: `<script>location.replace(${JSON.stringify(`${baseURL}/connected?code=good-code&state=${state}`)})</script>` });
    });
    await nav(nurse, "Apps");
    for (const name of ["Gmail", "Slack"]) {
      await nurse.getByRole("button", { name: `Sign in to ${name}`, exact: true }).click();
      await expect(nurse.getByText(`You are signed in to ${name}.`)).toBeVisible({ timeout: 60_000 });
      expect(nurse.url()).not.toContain("code=");
      if (name === "Gmail") await check(nurse, "connected");
      await nurse.getByRole("link", { name: "Go to your apps" }).click();
      await expect(nurse.getByRole("list", { name: "Your apps" })).toBeVisible({ timeout: 60_000 });
    }
    const answers = nurse.getByRole("log", { name: "Answers" });
    const ask = async (text: string) => { await nurse.getByLabel("Your question").fill(text); await nurse.getByRole("button", { name: "Ask", exact: true }).click(); };
    await ask("When is the meeting?");
    await expect(answers).toContainText("The meeting is at 4 pm");
    await ask("Are the beds full?");
    await expect(answers).toContainText("Looked in Slack");
    await ask("Tell Ravi that 4 pm is fine");
    await expect(nurse.getByText("You did not type this address: ravi@x.test")).toBeVisible();
    await check(nurse, "apps-approve");
    expect((await outside(nurse)).sent).toHaveLength(0);
    await nurse.getByRole("button", { name: "Yes, do it" }).click();
    await expect(answers).toContainText("Done. The app confirmed it.");
    expect((await outside(nurse)).sent).toHaveLength(1);

    await nurse.getByRole("textbox", { name: /^Question/ }).fill("Which meetings are today?");
    await nurse.getByRole("button", { name: "Save the question" }).click();
    await expect(nurse.getByRole("list", { name: "Your questions" })).toContainText("Not run yet");
    await outside(nurse, true);
    await nurse.reload();
    await expect(nurse.getByRole("list", { name: "Your questions" })).toContainText("The meeting is at 4 pm", { timeout: 60_000 });
    await check(nurse, "apps");
  });
  expect(problems).toEqual([]);
});
