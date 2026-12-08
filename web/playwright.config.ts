import { defineConfig } from "@playwright/test";
import { resolve } from "node:path";
import { tmpdir } from "node:os";

const backend = resolve(process.cwd(), "../backend");

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:3000",
    browserName: "chromium",
    headless: true,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: "../.venv/bin/python -m uvicorn sahay.main:app --host 127.0.0.1 --port 8000",
      cwd: backend,
      url: "http://127.0.0.1:8000/healthz",
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        SAHAY_ENV: "dev",
        SAHAY_DEV_LOGIN: "true",
        SAHAY_LLM_PROVIDER: "offline",
        SAHAY_DATA_DIR: resolve(tmpdir(), `sahay-phase4-playwright-${process.pid}`),
        SAHAY_REMINDER_INTERVAL_S: "0",
        // One browser runs every test from 127.0.0.1; lift the per-minute limits so the
        // full suite is not throttled. Production keeps the defaults.
        SAHAY_RATE_LIMIT_PER_MIN: "600",
        SAHAY_IP_RATE_LIMIT_PER_MIN: "1200",
      },
    },
    {
      command: process.env.PW_NEXT_COMMAND ?? "npm run dev -- --hostname 127.0.0.1",
      url: "http://127.0.0.1:3000",
      reuseExistingServer: false,
      timeout: 120_000,
      env: { ...process.env, NEXT_PUBLIC_DEMO_AUTH: "true", BACKEND_URL: "http://127.0.0.1:8000" },
    },
  ],
});
