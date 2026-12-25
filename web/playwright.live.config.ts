import { defineConfig } from "@playwright/test";
import { generateKeyPairSync, randomBytes } from "node:crypto";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

// A live client on this computer: its own data folder, a developer sign-in, and a made-up hospital system
// (backend/loadtest/clients_app.py). Nothing here can reach a real hospital, model or shared database.
const apiPort = process.env.PW_API_PORT ?? "8021", webPort = process.env.PW_WEB_PORT ?? "3021";
const api = `http://127.0.0.1:${apiPort}`, web = `http://127.0.0.1:${webPort}`;

// Playwright reads this file again in each worker; the workers inherit these values and must not make new ones.
process.env.SAHAY_DATA_DIR ??= mkdtempSync(join(tmpdir(), "sahay-live-e2e-"));
process.env.SAHAY_CONNECTION_KEYS ??= `${randomBytes(32).toString("base64url")}=`;
process.env.SAHAY_AUTH_SECRET ??= randomBytes(32).toString("hex");
process.env.SAHAY_TEST_FHIR_PEM ??= generateKeyPairSync("ec", { namedCurve: "P-384" }).privateKey.export({ type: "pkcs8", format: "pem" }).toString();
Object.assign(process.env, {
  SAHAY_ENV: "dev", SAHAY_DEV_LOGIN: "true", SAHAY_PLATFORM_LIVE: "true", SAHAY_LLM_PROVIDER: "offline", SAHAY_DATABASE_URL: "", SAHAY_REDIS_URL: "",
  GEMINI_API_KEY: "", ANTHROPIC_API_KEY: "", SAHAY_REMINDER_INTERVAL_S: "0", SAHAY_RATE_LIMIT_PER_MIN: "600", SAHAY_IP_RATE_LIMIT_PER_MIN: "1200",
  SAHAY_WEB_PUBLIC_URL: web, PW_PYTHON: process.env.PW_PYTHON ?? "../.venv/bin/python",
});

export default defineConfig({
  testDir: "./e2e-live",
  outputDir: "./test-results/live",
  timeout: 180_000,
  expect: { timeout: 20_000 },
  workers: 1,
  reporter: "list",
  use: { baseURL: web, browserName: "chromium", channel: process.env.PW_CHANNEL, headless: true, screenshot: "only-on-failure", trace: "retain-on-failure" },
  webServer: [
    {
      command: `${process.env.PW_PYTHON} -m uvicorn loadtest.clients_app:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: resolve(process.cwd(), "../backend"), url: `${api}/healthz`, reuseExistingServer: false, timeout: 120_000,
    },
    {
      command: `npx next dev -p ${webPort} --hostname 127.0.0.1`, url: `${web}/workspace`, reuseExistingServer: false, timeout: 120_000,
      env: { ...process.env as Record<string, string>, NEXT_PUBLIC_PLATFORM_LIVE: "true", BACKEND_URL: api },
    },
  ],
});
