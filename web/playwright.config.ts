import { defineConfig } from "@playwright/test";
import { resolve } from "node:path";
import { tmpdir } from "node:os";
import { randomBytes } from "node:crypto";

const backend = resolve(process.cwd(), "../backend");
// Override when something else on the machine holds the usual ports.
const apiPort = process.env.PW_API_PORT ?? "8000";
const webPort = process.env.PW_WEB_PORT ?? "3000";
const api = `http://127.0.0.1:${apiPort}`;
const web = `http://127.0.0.1:${webPort}`;
const demoMode = process.env.BASE_URL === web;
// CI installs the backend into its own interpreter, not ../.venv.
const python = process.env.PW_PYTHON ?? "../.venv/bin/python";

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: {
    baseURL: web,
    browserName: "chromium",
    channel: process.env.PW_CHANNEL, // "chrome" uses the installed browser in place of a download
    headless: true,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `${python} -m uvicorn sahay.main:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: backend,
      url: `${api}/healthz`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        // backend/.env can point at a shared database; a test never uses it.
        SAHAY_DATABASE_URL: "",
        SAHAY_REDIS_URL: "",
        SAHAY_ENV: demoMode ? "demo" : "dev",
        SAHAY_FLAG_DISCLAIMER_GATE: demoMode ? "true" : "false",
        ...(demoMode ? { SAHAY_AUTH_SECRET: randomBytes(32).toString("hex") } : {}),
        SAHAY_DEV_LOGIN: "true",
        SAHAY_LLM_PROVIDER: "offline",
        SAHAY_DATA_DIR: resolve(tmpdir(), `sahay-phase4-playwright-${process.pid}`),
        SAHAY_REMINDER_INTERVAL_S: "0",
        SAHAY_MCP_PUBLIC_URL: api,  // offer MCP to outside clients (connect.spec)
        SAHAY_WEB_PUBLIC_URL: web,
        // One browser runs every test from 127.0.0.1; lift the per-minute limits so the
        // full suite is not throttled. Production keeps the defaults.
        SAHAY_RATE_LIMIT_PER_MIN: "600",
        SAHAY_IP_RATE_LIMIT_PER_MIN: "1200",
      },
    },
    {
      command: process.env.PW_NEXT_COMMAND ?? `npx next dev -p ${webPort} --hostname 127.0.0.1`,
      url: web,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { ...process.env, NEXT_PUBLIC_DEMO_AUTH: "true", BACKEND_URL: api },
    },
  ],
});
