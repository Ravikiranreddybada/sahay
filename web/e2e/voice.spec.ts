import { expect, test } from "@playwright/test";
import { acceptNotice } from "./notice";

/**
 * Record, transcribe on the server, check the text, send, listen. By default the transcription is stubbed.
 * With STT_WAV (a spoken question) and a stack that has SAHAY_STT_ENDPOINT, the real service hears it.
 */
const wav = process.env.STT_WAV;
test.beforeEach(async ({ page }) => { await acceptNotice(page); });

test.use({
  viewport: { width: 375, height: 812 },
  permissions: ["microphone"],
  launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", ...(wav ? [`--use-file-for-fake-audio-capture=${wav}`] : [])] },
});

test("a spoken question becomes text to check before it is sent, and the reply can be read aloud", async ({ page }) => {
  await page.addInitScript(() => {
    (window as never as { spoken: string[] }).spoken = [];
    window.speechSynthesis.speak = (u) => { (window as never as { spoken: string[] }).spoken.push(`${u.lang} ${u.text}`); };
  });
  if (!wav) {
    await page.route("**/v1/media/voice", (r) => r.fulfill({ json: { server: true } }));
    await page.route("**/v1/media/transcriptions", (r) => r.fulfill({ json: { text: "Where is my order ORD-1042?", language: "en" } }));
  }
  const asked: string[] = [];
  page.on("request", (r) => { if (r.url().includes("/v1/chat")) asked.push(r.url()); });

  const offered = page.waitForResponse("**/v1/media/voice");
  await page.goto("/app");
  expect((await (await offered).json()).server).toBe(true);
  await expect(page.getByRole("radio", { name: "हिं" })).toBeVisible();
  await page.getByRole("button", { name: "Speak your message" }).click();
  await page.waitForTimeout(wav ? 5000 : 800);
  await page.getByRole("button", { name: "Stop voice input" }).click();
  const box = page.getByRole("textbox", { name: "Message" });
  await expect(box).toHaveValue(/order/i, { timeout: 60_000 });
  expect(asked).toEqual([]);  // shown, not sent
  console.log("heard:", await box.inputValue());

  await box.fill("Where is my order ORD-1042?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".entries")).toContainText("ORD-1042");
  await page.getByRole("button", { name: "Read aloud" }).last().click();
  const spoken = await page.evaluate(() => (window as never as { spoken: string[] }).spoken);
  expect(spoken[0]).toContain("en-IN");
  expect(spoken[0]).toContain("ORD-1042");
  expect(spoken[0]).not.toContain("[");
});
