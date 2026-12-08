import base from "./playwright.config";
import { defineConfig } from "@playwright/test";

// Same stack as playwright.config.ts on other ports (3100 web, 8100 API), for running the
// audit while a dev server already holds 3000/8000. The web side is a production build.
const servers = base.webServer as { command: string; url: string; env?: Record<string, string> }[];
export default defineConfig({
  ...base,
  use: { ...base.use, baseURL: "http://127.0.0.1:3100" },
  webServer: [
    { ...servers[0], command: servers[0].command.replace("--port 8000", "--port 8100"), url: "http://127.0.0.1:8100/healthz" },
    {
      ...servers[1],
      command: "npx next build && npx next start -p 3100 --hostname 127.0.0.1",
      timeout: 300_000,
      url: "http://127.0.0.1:3100",
      env: { ...(servers[1].env ?? {}), BACKEND_URL: "http://127.0.0.1:8100" },
    },
  ],
});
