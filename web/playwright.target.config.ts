import { defineConfig } from "@playwright/test";

// Runs browser tests against an already running demo-mode stack (local or the live site):
//   BASE_URL=https://... [OPS_KEY=...] npx playwright test -c playwright.target.config.ts demo-mode
export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  timeout: 180_000,
  expect: { timeout: 60_000 },
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  use: { baseURL: process.env.BASE_URL, browserName: "chromium", headless: true, screenshot: "only-on-failure" },
});
