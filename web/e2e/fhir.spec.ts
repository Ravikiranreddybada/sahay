import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";

const bundle = {
  resourceType: "Bundle", type: "collection",
  entry: [{ resource: { resourceType: "MedicationStatement", status: "active", medicationCodeableConcept: { text: "Dolo 650" }, dosage: [{ text: "when needed" }] } }],
};

test("a FHIR file is reviewed, saved and downloaded again", async ({ page }) => {
  await page.goto("/app");  // the notice is accepted once, in the chat
  await page.getByRole("textbox", { name: "Message" }).fill("Where is my order ORD-1042?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".entries")).toContainText("ORD-1042");
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();

  await page.getByLabel("Upload prescription or lab report").setInputFiles({ name: "records.fhir.json", mimeType: "application/json", buffer: Buffer.from(JSON.stringify(bundle)) });
  await page.getByRole("button", { name: "Save these rows to my record" }).click();
  await expect(page.getByRole("cell", { name: /Dolo 650/ }).first()).toBeVisible();

  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Records as FHIR" }).click();
  const saved = JSON.parse(readFileSync((await (await download).path())!, "utf8"));
  expect(saved.resourceType).toBe("Bundle");
  expect(JSON.stringify(saved)).toContain("Dolo 650");
});
