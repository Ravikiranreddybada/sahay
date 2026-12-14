import { expect, test } from "@playwright/test";

test("visiting without a complete link shows instructions without an API request", async ({ page }) => {
  const requests: string[] = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/v1/briefs/open")) requests.push(request.url());
  });
  await page.goto("/brief");
  await expect(page.getByRole("alert").filter({ hasText: "Open the full link" })).toBeVisible();
  expect(requests).toEqual([]);
});

test("a doctor opens the shared brief without signing in, and removing the link closes it", async ({ page, browser }) => {
  await page.goto("/app");  // the notice is accepted once, in the chat
  await page.getByRole("textbox", { name: "Message" }).fill("Where is my order ORD-1042?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".entries")).toContainText("ORD-1042");
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  await page.getByRole("tab", { name: /Venkat/ }).click();

  const share = page.getByRole("group", { name: "Share the brief" });
  await share.getByRole("button", { name: "Share with a doctor" }).click();
  await expect(share.getByRole("button", { name: "Remove link" })).toHaveCount(0);  // nothing made yet
  await share.getByRole("button", { name: "Yes, make the link" }).click();
  const url = await share.locator("a").getAttribute("href");
  expect(url).toContain("/brief#");

  const doctor = await (await browser.newContext()).newPage();  // another person: no session at all
  const logged: string[] = [];
  doctor.on("request", (r) => logged.push(r.url()));
  await doctor.goto(url!);
  await expect(doctor.getByRole("heading", { name: "Current medicines" })).toBeVisible();
  await expect(doctor.getByText("For Venkat, shared by the family.")).toBeVisible();
  await doctor.screenshot({ path: process.env.BRIEF_SHOT ?? "test-results/brief.png", fullPage: true });
  await expect(doctor.getByRole("button", { name: "Print or save as PDF" })).toBeVisible();
  expect(logged.filter((u) => u.includes(url!.split("#")[1]) && !u.includes("#"))).toEqual([]);
  await doctor.emulateMedia({ media: "print" });
  expect(await doctor.locator("main.page").evaluate((e) => e.scrollHeight - e.clientHeight)).toBeLessThanOrEqual(1);  // nothing cut off in print
  await doctor.emulateMedia({ media: "screen" });

  await share.getByRole("button", { name: "Remove link" }).click();
  await expect(share.getByRole("button", { name: "Remove link" })).toHaveCount(0);
  await doctor.reload();
  await expect(doctor.getByRole("alert").filter({ hasText: "no longer available" })).toBeVisible();
});
