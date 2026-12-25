import { randomBytes } from "node:crypto";
import { defineConfig } from "@playwright/test";
import base from "./playwright.live.config";

// The live workspace with e-mail, Gmail, Slack, Gemini and a receiver of webhooks. All are stand-ins in the API process
// (backend/loadtest/outside_app.py), so nothing leaves this computer.
process.env.SAHAY_OUTBOX_ENCRYPTION_KEY ??= `${randomBytes(32).toString("base64url")}=`;
Object.assign(process.env, { SAHAY_EMAIL_API_KEY: "stand-in", SAHAY_EMAIL_FROM: "Sahay <no-reply@sahay.test>" });

const [api, web] = base.webServer as { command: string; url: string }[];
process.env.OUTSIDE_URL = new URL(api.url).origin;

export default defineConfig({
  ...base,
  testDir: "./e2e-outside",
  outputDir: "./test-results/outside",
  // The made-up website of the client is "public"; this Sahay runs on this computer. A real one is public too.
  use: { ...base.use, actionTimeout: 15_000, launchOptions: { args: ["--disable-features=LocalNetworkAccessChecks"] } },
  webServer: [{ ...api, command: api.command.replace("clients_app", "outside_app") }, web],
});
