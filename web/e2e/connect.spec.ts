import { createHash, randomBytes } from "node:crypto";
import { expect, test } from "@playwright/test";

/**
 * An outside app connects over MCP: the test plays the app (register, PKCE, token, tool call)
 * and the browser plays the person (approve, see the connection, remove it).
 */
const API = `http://127.0.0.1:${process.env.PW_API_PORT ?? "8000"}`;
const REDIRECT = "http://localhost:9911/callback";

test("an outside app is approved, reads one account, and is cut off from the Health screen", async ({ page, request }) => {
  const meta = await request.get(`${API}/.well-known/oauth-authorization-server`);
  test.skip(!meta.ok(), "this stack does not offer MCP to outside clients");

  const registered = await request.post(`${API}/register`, { data: { redirect_uris: [REDIRECT], client_name: "Desk assistant", token_endpoint_auth_method: "none" } });
  const { client_id } = await registered.json();
  const verifier = randomBytes(48).toString("base64url");
  const challenge = createHash("sha256").update(verifier).digest("base64url");
  const authorize = `${API}/authorize?${new URLSearchParams({ response_type: "code", client_id, redirect_uri: REDIRECT, state: "s1", code_challenge: challenge, code_challenge_method: "S256" })}`;

  await page.goto("/app");  // the notice is accepted once, in the chat
  await page.getByRole("textbox", { name: "Message" }).fill("Where is my order ORD-1042?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.locator(".entries")).toContainText("ORD-1042");

  let callback = "";
  await page.route(`${REDIRECT}*`, async (route) => { callback = route.request().url(); await route.fulfill({ body: "back in the app" }); });
  await page.goto(authorize);
  await expect(page.getByRole("heading", { name: "Connect an app to Sahay" })).toBeVisible();
  await expect(page.getByText("Desk assistant")).toBeVisible();
  await expect(page.getByRole("listitem").filter({ hasText: "Insurance claims" })).toBeVisible();
  await page.getByRole("button", { name: "Allow" }).click();
  await expect(page.getByText("back in the app")).toBeVisible();

  const code = new URL(callback).searchParams.get("code")!;
  const token = await (await request.post(`${API}/token`, { form: { grant_type: "authorization_code", client_id, code, code_verifier: verifier, redirect_uri: REDIRECT } })).json();
  const rpc = (method: string, params: object) => request.post(`${API}/mcp-gateway`, {
    headers: { authorization: `Bearer ${token.access_token}`, accept: "application/json, text/event-stream" },
    data: { jsonrpc: "2.0", id: 1, method, params },
  });
  const read = await (await rpc("tools/call", { name: "get_order_status", arguments: { order_id: "ORD-1042" } })).json();
  expect(read.result.structuredContent.order_id).toBe("ORD-1042");

  await page.goto("/app");
  await page.locator("nav.nav").getByRole("tab", { name: "Health" }).click();
  const panel = page.getByRole("region", { name: "Connected apps" });
  await expect(panel).toContainText("Desk assistant");
  await panel.getByRole("button", { name: "Remove access" }).first().click();
  await expect(panel).toContainText("Nothing is connected.");
  expect((await rpc("tools/list", {})).status()).toBe(401);
});
