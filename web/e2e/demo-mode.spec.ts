import { expect, test, type Page } from "@playwright/test";

/**
 * What a visitor sees of the public demo's privacy and safety rules (SAHAY_ENV=demo):
 * private copies of the demo families, a read-only operations view, the disclaimer,
 * emergencies, uploads and account deletion.
 */
test.skip(!process.env.BASE_URL, "needs a demo-mode stack: set BASE_URL");

async function openApp(page: Page) {
  await page.goto("/app");
  await expect(page.getByRole("textbox", { name: "Message" })).toBeVisible();
}

/** Send a message and return the reply, accepting the disclaimer the first time it is asked. */
async function ask(page: Page, message: string) {
  const answers = page.locator(".entry-a:not(.writing)");
  const before = await answers.count();
  await page.getByRole("textbox", { name: "Message" }).fill(message);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(answers).toHaveCount(before + 1, { timeout: 90_000 });
  // A finished reply has a footer; a reply held for the notice has the accept button instead.
  const accept = answers.last().locator(".sign button.primary", { hasText: /accept/i });
  await expect(answers.last().locator(".entry-foot").or(accept)).toBeVisible({ timeout: 90_000 });
  await expect(page.locator(".entries")).not.toHaveAttribute("aria-busy", "true"); // the words appear one by one
  if (await accept.count()) {
    await accept.click();
    await expect(answers).toHaveCount(before + 1, { timeout: 90_000 });
    await expect(answers.last().locator(".entry-foot")).toBeVisible({ timeout: 90_000 });
  }
  return answers.last();
}

test("a sleeping server is announced, and the notice goes away when it answers", async ({ page }) => {
  let release: () => void = () => {};
  const awake = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/api/readyz", async (route) => { await awake; await route.continue(); });
  await page.goto("/");
  await expect(page.getByRole("status").filter({ hasText: "Waking the server" })).toBeVisible({ timeout: 10_000 });
  release();
  await expect(page.getByRole("status").filter({ hasText: "Waking the server" })).toHaveCount(0);
});

test("the disclaimer appears before the first message", async ({ page }) => {
  await openApp(page);
  const accept = page.getByRole("button", { name: "I accept" });
  await expect(accept).toBeVisible();
  await expect(page.locator(".sign")).toContainText("112");
  await accept.click();
  await expect(accept).toHaveCount(0);
  await expect(await ask(page, "Where is my order ORD-1042?")).toContainText("ORD-1042");
  await expect(accept).toHaveCount(0);
});

test("consent accepted while the first response is in flight resumes the message once", async ({ page }) => {
  await openApp(page);
  const accept = page.getByRole("button", { name: "I accept" });
  await expect(accept).toBeVisible();
  let submissions = 0;
  page.on("request", (request) => {
    if (request.url().endsWith("/api/v1/chat/stream")) submissions++;
  });
  let release = () => {};
  let denied = () => {};
  const held = new Promise<void>((resolve) => { release = resolve; });
  const denialArrived = new Promise<void>((resolve) => { denied = resolve; });
  await page.route("**/api/v1/chat/stream", async (route) => {
    const response = await route.fetch();
    expect(await response.text()).toContain('"consent_required"');
    denied();
    await held;
    await route.fulfill({ response });
  }, { times: 1 });

  const question = "Where is my order ORD-1042?";
  await page.getByRole("textbox", { name: "Message" }).fill(question);
  await page.getByRole("button", { name: "Send" }).click();
  try {
    await denialArrived;
    await accept.click();
    await expect(accept).toHaveCount(0);
  } finally {
    release();
  }
  await expect(page.locator(".entry-a .answer")).toContainText(/out for delivery/i, { timeout: 45_000 });
  await expect(page.locator(".entry-q").filter({ hasText: question })).toHaveCount(1);
  expect(submissions).toBe(2);
});

test("patient chat returns focused answers and no diagnostics on a phone-sized screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openApp(page);
  await page.getByRole("button", { name: "I accept" }).click();

  const order = await ask(page, "Where is my order?");
  expect(new Set((await order.innerText()).match(/ORD-\d+/g)).size).toBe(1);
  const bp = await ask(page, "Can I take ibuprofen with my father's BP medicine?");
  await expect(bp).toContainText("exact name of the blood pressure medicine");
  await expect(bp).not.toContainText(/aspirin|clopidogrel|Verified/i);
  await expect(await ask(page, "Show me Priya's reports")).toContainText(/no family member|consent/i);
  await expect(await ask(page, "What is my blood group?")).toContainText("blood typing report");
  const urgent = await ask(page, "My father has chest pain and can't breathe");
  await expect(urgent.getByRole("alert")).toContainText("112");
  await expect(urgent).not.toContainText("has been alerted");

  await page.getByRole("button", { name: "Answer sources" }).click();
  await expect(page.getByRole("complementary", { name: "Answer sources" })).toBeInViewport();
  await expect(page.getByText(/Tokens in \/ out|Live tool calls|^Cost$/)).toHaveCount(0);
});

test("consultation confirmation identifies the appointment and patient", async ({ page }) => {
  await openApp(page);
  await page.getByRole("button", { name: "I accept" }).click();
  const options = await ask(page, "Find me a dermatologist slot in Bangalore");
  const slot = (await options.innerText()).match(/S-\d{3}/)?.[0];
  expect(slot).toBeTruthy();
  await page.getByRole("textbox", { name: "Message" }).fill(`Book slot ${slot}`);
  await page.getByRole("button", { name: "Send" }).click();
  const prompt = page.locator(".entry-a .sign").last();
  await expect(prompt).toContainText(/Dr\..*\d{4}-\d{2}-\d{2} \d{2}:\d{2} IST.*for .*account holder/i);
  await prompt.getByRole("button", { name: "No, don’t" }).click();
  await expect(prompt).toHaveCount(0);
});

test("one visitor's cancellation is not seen by another", async ({ browser }) => {
  const [a, b] = [await browser.newContext(), await browser.newContext()];
  const [one, two] = [await a.newPage(), await b.newPage()];
  await openApp(one);
  await ask(one, "Cancel order ORD-1043");
  await one.getByRole("button", { name: "Yes, go ahead" }).click();
  await expect(one.locator(".entry-a .answer").last()).toContainText(/cancel/i, { timeout: 90_000 });
  await expect(await ask(one, "Where is my order ORD-1043?")).toContainText(/cancel/i);
  await openApp(two);
  await expect(await ask(two, "Where is my order ORD-1043?")).toContainText(/packed/i);
  await a.close();
  await b.close();
});

test("emergencies, unsupported scripts and Telugu are handled", async ({ page }) => {
  await openApp(page);
  await ask(page, "Where is my order ORD-1042?");
  await expect((await ask(page, "పాము కరిచింది")).getByRole("alert")).toBeVisible();
  for (const message of [
    "I have severe chest pain and cannot breathe.",
    "Mere seene mein bahut dard hai aur saans nahi aa rahi.",
    "मेरे सीने में तेज दर्द है और सांस नहीं आ रही है।",
  ]) {
    const urgent = await ask(page, message);
    await expect(urgent.getByRole("alert")).toContainText("112");
    await expect(urgent).toContainText("This demo has no care agent on duty");
    await expect(urgent).not.toContainText(/alerting|connecting.*agent/);
  }
  await expect(await ask(page, "നിങ്ങൾക്ക് എന്നെ സഹായിക്കാമോ")).toContainText("I can't understand this language yet");
});

test("operations is read-only and shows only your own activity until unlocked", async ({ page }) => {
  await openApp(page);
  const mine = `Where is my order ORD-1044? ref ${Date.now().toString(36)}`;
  await ask(page, mine);
  await ask(page, "I have severe chest pain");  // opens a handoff ticket
  await page.getByRole("tab", { name: "Operations" }).click();
  const banner = page.getByRole("region", { name: "Operations access" });
  await expect(banner).toContainText("Read-only view");
  await expect(page.locator("table.dense tbody")).toContainText("ORD-1044");
  const users = await page.locator("table.dense tbody .cell-sub").allInnerTexts();
  expect(new Set(users.map((u) => u.split(" · ")[0].split("-")[1])).size).toBe(1);

  await page.locator("nav.nav").getByRole("tab", { name: "Knowledge" }).click();
  await expect(page.getByRole("heading", { name: "Knowledge base" })).toBeVisible();
  await expect(page.getByRole("button", { name: /Re-index/ })).toHaveCount(0);
  await expect(page.getByRole("cell", { name: "P1" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Resolve" })).toHaveCount(0);

  await banner.getByLabel("Operations key").fill("not-the-key");
  await banner.getByRole("button", { name: "Unlock" }).click();
  await expect(banner.getByRole("alert")).toContainText("not right");
  if (process.env.OPS_KEY) {
    await banner.getByLabel("Operations key").fill(process.env.OPS_KEY);
    await banner.getByRole("button", { name: "Unlock" }).click();
    await expect(banner).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Re-index/ })).toBeVisible();
    await expect(page.getByRole("button", { name: "Resolve" }).first()).toBeVisible();
  }
});

test("a care request is logged honestly, and an operations reply reaches the member", async ({ page }) => {
  await openApp(page);
  const answer = await ask(page, "I want to talk to a human");
  await expect(answer).toContainText("nobody is on duty");
  const mine = page.locator(".care-requests");
  await mine.locator("summary").click();
  await expect(mine).toContainText("No reply yet");
  test.skip(!process.env.OPS_KEY, "needs OPS_KEY to reply");

  const ticket = (await mine.locator(".mono").first().textContent())!.trim(); // innerText is empty while the row still opens
  await page.getByRole("tab", { name: "Operations" }).click();
  const banner = page.getByRole("region", { name: "Operations access" });
  await banner.getByLabel("Operations key").fill(process.env.OPS_KEY!);
  await banner.getByRole("button", { name: "Unlock" }).click();
  await expect(banner).toHaveCount(0);
  await page.locator("nav.nav").getByRole("tab", { name: "Knowledge" }).click();
  await page.getByLabel(`Reply to ${ticket}`).fill("A specialist has read this. (test reply)");
  await page.getByRole("row").filter({ hasText: ticket }).getByRole("button", { name: "Send reply" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Reply sent" })).toBeVisible();

  await page.getByRole("tab", { name: "Patient" }).click();
  // it arrives without pressing anything
  await expect(mine.locator("summary")).toContainText("1 reply", { timeout: 30_000 });
  if (!(await mine.evaluate((d) => (d as HTMLDetailsElement).open))) await mine.locator("summary").click();
  await expect(mine).toContainText("A specialist has read this");
});

test("the WhatsApp simulator works on the visitor's own number", async ({ page }) => {
  await openApp(page);
  await ask(page, "Where is my order ORD-1042?");
  await page.locator("nav.nav").getByRole("tab", { name: "WhatsApp" }).click();
  await expect(page.getByLabel("From number").locator("option")).toHaveCount(4);
  await expect(page.getByLabel("From number")).toContainText("your copy");
  await page.getByLabel("WhatsApp message").fill("Where is my order ORD-1042?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".wa-thread .wa-msg:not(.mine)").last()).toContainText(/ORD-1042|notice|accept/i);
  // a write is confirmed only with the one-time code from the prompt
  await page.getByLabel("WhatsApp message").fill("Cancel order ORD-1043");
  await page.getByRole("button", { name: "Send" }).click();
  await page.getByRole("button", { name: "Yes, go ahead" }).last().click();
  await expect(page.locator(".wa-thread .wa-msg:not(.mine)").last()).toContainText(/cancelled/i);
  await page.getByRole("tab", { name: "Operations" }).click();
  await page.locator("nav.nav").getByRole("tab", { name: "Messages" }).click();
  await page.getByRole("button", { name: /Run reminder sweep/ }).click();
  await expect(page.getByRole("status")).toContainText(/Reminders for/);
});

test("a number is linked with a one-time code, and can be unlinked", async ({ page }) => {
  await openApp(page);
  await page.locator("nav.nav").getByRole("tab", { name: "WhatsApp" }).click();
  const mine = page.getByRole("region", { name: "Your numbers" });
  await expect(mine.locator("li")).toHaveCount(1);
  const spare = await page.getByLabel("From number").locator("option", { hasText: "Spare" }).getAttribute("value");
  await mine.getByRole("button", { name: "Get a link code" }).click();
  await mine.getByRole("button", { name: "Send it from the spare number" }).click();
  await expect(page.getByLabel("From number")).toHaveValue(spare!);
  await expect(page.locator(".wa-thread .wa-msg:not(.mine)").last()).toContainText("now linked");
  await mine.getByRole("button", { name: "Refresh" }).click();
  await expect(mine.locator("li")).toHaveCount(2);
  await page.getByLabel("WhatsApp message").fill("Where is my order ORD-1042?");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.locator(".wa-thread .wa-msg:not(.mine)").last()).toContainText(/ORD-1042|notice|accept/i);
  await mine.getByRole("button", { name: "Unlink all" }).click();
  await expect(mine).toContainText("No number is linked");
});

test("family access can be seen and withdrawn, and the records close", async ({ page }) => {
  await openApp(page);
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  const family = page.getByRole("region", { name: "Family access" });
  await expect(family).toContainText("Shares");
  await family.getByRole("button", { name: "Stop my access" }).click();
  await family.getByRole("button", { name: "Yes, stop my access" }).click();
  await expect(family.getByRole("status")).toContainText("Access stopped");
  await expect(family).toContainText("Not sharing with you");
  // no way to deliver a code in the public demo, so asking again is not offered
  await expect(family.getByRole("button", { name: "Ask for access" })).toHaveCount(0);
  await page.getByRole("tab", { name: /father/i }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Access closed" })).toBeVisible();
});

function pdf(text: string, padding: number): Buffer {
  const stream = `BT /F1 12 Tf 72 720 Td (${text}) Tj ET`;
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  const parts = [Buffer.from("%PDF-1.4\n%\xff\xfe\xfd\n", "latin1")];
  const offsets: number[] = [];
  let size = parts[0].length;
  const push = (b: (typeof parts)[number]) => { parts.push(b); size += b.length; };
  objects.forEach((body, i) => { offsets.push(size); push(Buffer.from(`${i + 1} 0 obj\n${body}\nendobj\n`, "latin1")); });
  // a binary filler object: a text round trip anywhere on the way would corrupt it
  const filler = Buffer.alloc(padding, 0xff);
  offsets.push(size);
  push(Buffer.concat([Buffer.from(`6 0 obj\n<< /Length ${padding} >>\nstream\n`), filler, Buffer.from("\nendstream\nendobj\n")]));
  const xref = size;
  push(Buffer.from(`xref\n0 7\n0000000000 65535 f \n${offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("")}trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`));
  return Buffer.concat(parts);
}

test("a large PDF is readable on a phone and remains a draft until confirmed", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await openApp(page);
  await page.getByRole("button", { name: "Open menu", exact: true }).click();
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  const line = `Paracetamol 650 mg twice daily ${"REFERENCE".repeat(10)}`;
  await page.getByLabel("Upload prescription or lab report").setInputFiles({ name: "rx.pdf", mimeType: "application/pdf", buffer: pdf(line, 2_000_000) });
  // the offline engine shows the text it read; a model shows rows to check
  const row = page.getByLabel("Medicine 1", { exact: true });
  await expect(page.getByText("Paracetamol 650 mg twice daily").or(row)).toBeVisible({ timeout: 90_000 });
  if (await row.count()) await expect(row).toHaveValue(/paracetamol/i);
  await expect(page.getByText("rx.pdf").locator("..")).toContainText("draft");
  expect(await page.locator(".page.report").evaluate((element) => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(1);
  await expect(page.getByRole("button", { name: "Delete account" })).toHaveCount(0);
  await page.getByRole("button", { name: /Save this reviewed document|Save these rows/ }).click();
  await expect(page.getByText("Saved after your confirmation.")).toBeVisible();
});

test("an account can be deleted, and then cannot log in", async ({ page }) => {
  const email = `delete-${Date.now()}@example.com`;
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("Delete Me");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("care-pass-123");
  await page.getByRole("button", { name: /Create account/ }).click();
  await expect(page).toHaveURL(/\/app$/);
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  await page.getByRole("button", { name: "Delete account" }).click();
  await page.getByRole("button", { name: "Delete my account for good" }).click();
  await expect(page).toHaveURL(/account=deleted/);
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("care-pass-123");
  await page.getByRole("button", { name: /^Log in/ }).click();
  await expect(page.locator("form").getByRole("alert")).toContainText("don't match");
});

test("a new account can take sample records and add a child", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Your name").fill("New Member");
  await page.getByLabel("Email").fill(`new-${Date.now()}@example.com`);
  await page.getByLabel("Password", { exact: true }).fill("care-pass-123");
  await page.getByRole("button", { name: /Create account/ }).click();
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByText("New Member", { exact: true })).toBeVisible();
  await expect(page.getByRole("combobox", { name: "Signed in as" })).toHaveCount(0);
  await page.locator("nav.nav").getByRole("tab", { name: "WhatsApp" }).click();
  await expect(page.getByText(/WhatsApp messaging is unavailable/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Run reminder sweep" })).toHaveCount(0);
  await expect(page.getByText(/U100[123]/)).toHaveCount(0);
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  const records = page.getByRole("region", { name: "Your records" });
  await records.getByRole("button", { name: "Add sample records" }).click();
  await expect(records.getByRole("status")).toContainText("Sample records added");
  await expect(page.getByRole("tab", { name: /father/i })).toBeVisible();
  await expect(page.getByRole("cell", { name: /Glycomet/ })).toBeVisible();

  await records.getByLabel("Family member's name").fill("Meera");
  await records.getByLabel("Date of birth").fill(new Date(Date.now() - 60 * 864e5).toISOString().slice(0, 10));
  await records.getByRole("button", { name: "Add family member" }).click();
  await expect(records.getByRole("status")).toContainText("Meera added");

  await page.locator("nav.nav").getByRole("tab", { name: "Chat" }).click();
  await expect(await ask(page, "Where is my order ORD-1042?")).toContainText("ORD-1042");
  await expect(await ask(page, "when is Meera's next vaccine due?")).toContainText("dose");
});
