import { expect, test, type Page } from "@playwright/test";
import { acceptNotice } from "./notice";

// Runs against the public demo's settings, in its own CI step, because it opens each view many times.
test.skip(!process.env.BASE_URL, "needs a demo-mode stack: set BASE_URL");

/** Every visible control of every view: it has a name, a good size, a focus ring and a hover, and a click does something. */
type View = { path: string; shell?: boolean; before?: (page: Page) => Promise<void> };
const ask = (text: string) => async (page: Page) => {
  await acceptNotice(page);
  await page.getByRole("textbox", { name: "Message" }).fill(text);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Helpful", exact: true }).first()).toBeVisible();
};
const VIEWS: Record<string, View> = {
  "home page": { path: "/", shell: true }, "demo studio": { path: "/demo" }, "demo hub": { path: "/demos" }, "analytics page": { path: "/analytics" },
  metrics: { path: "/metrics" }, "log in": { path: "/login" }, "sign up": { path: "/signup" }, "not found": { path: "/no-such-page" },
  chat: { path: "/app", shell: true }, "chat answer": { path: "/app", before: ask("What is the refund policy?") },
  "chat confirmation": { path: "/app", before: async (page) => {
    await acceptNotice(page);
    await page.getByRole("textbox", { name: "Message" }).fill("Cancel order ORD-1043");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("button", { name: /^Yes/ }).first()).toBeVisible();
  } },
  health: { path: "/app?view=health" }, whatsapp: { path: "/app?view=whatsapp" }, traces: { path: "/app?view=traces" },
  evals: { path: "/app?view=evals" }, "app knowledge": { path: "/app?view=knowledge" },
  ...Object.fromEntries(["setup", "brand", "agents", "knowledge", "connections", "reports", "requests", "analytics"]
    .map((v) => [`console ${v}`, { path: `/console?org=sunrise&view=${v}`, shell: v === "setup" }])),
};
const CONTROL = "button, summary, select, [role=button], a[href], input:not([type=hidden]), textarea";

async function open(page: Page, view: View) {
  await page.goto(view.path);
  await page.waitForLoadState("networkidle");
  const accept = page.getByRole("button", { name: "I accept" });
  if (!view.before && await accept.isVisible()) { await accept.click(); await expect(accept).toBeHidden(); }
  await view.before?.(page);
}

/** Runs in the page. A link inside a sentence may be small (WCAG 2.5.8); a field inside a label uses the size of the label. */
function measure({ selector, min }: { selector: string; min: number }) {
  const out: string[] = [];
  for (const el of document.querySelectorAll<HTMLElement>(selector)) {
    if (!el.checkVisibility({ visibilityProperty: true, opacityProperty: true }) && !el.matches("input")) continue;
    if (el.closest("[aria-hidden=true], [inert], nextjs-portal") || !el.getClientRects().length) continue;
    const box = (el.closest("label") ?? el).getBoundingClientRect();
    if (box.width <= 1 || box.right <= 0) continue; // screen-reader text and closed drawers
    const field = el.matches("input, select, textarea");
    const name = (el.getAttribute("aria-label") || el.innerText || el.title || el.querySelector("title")?.textContent
      || (el as HTMLInputElement).labels?.[0]?.textContent || (field && (el as HTMLInputElement).placeholder) || (el.getAttribute("aria-labelledby") ?? "")).trim();
    const id = `${el.tagName.toLowerCase()}${el.className ? `.${String(el.className).split(" ")[0]}` : ""} "${name.slice(0, 40)}"`;
    if (!name) out.push(`${id}: no name`);
    const css = getComputedStyle(el);
    const inText = el.matches("a, button") && css.display === "inline" || (el.matches("a, button") && !!el.closest("p, dd, blockquote, td"));
    if (!inText && (box.height < min - .5 || box.width < min - .5)) out.push(`${id}: ${Math.round(box.width)}x${Math.round(box.height)}`);
    if (el.matches("button, summary, select") && !el.matches(":disabled") && css.cursor !== "pointer") out.push(`${id}: cursor ${css.cursor}`);
    if (el.matches("button, summary") && el.scrollWidth > el.clientWidth + 1 && css.display !== "inline") out.push(`${id}: text is cut`);
    if (!el.matches(":disabled, [tabindex='-1']")) {
      const rest = css.boxShadow;
      el.focus({ focusVisible: true, preventScroll: true } as FocusOptions);
      const now = getComputedStyle(el), wrap = getComputedStyle(el.parentElement!);
      const ring = (c: CSSStyleDeclaration) => c.outlineStyle !== "none" && parseFloat(c.outlineWidth) >= 2;
      if (document.activeElement === el && !ring(now) && !ring(wrap) && now.boxShadow === rest && wrap.boxShadow === "none") out.push(`${id}: no focus ring`);
      el.blur();
    }
  }
  return [...new Set(out)];
}

for (const [name, view] of Object.entries(VIEWS)) {
  test(`${name}: every control has a name, a size, a pointer and a focus ring`, async ({ page }) => {
    const found: string[] = [];
    for (const [width, min] of [[390, 44], [1440, 24]]) {
      await page.setViewportSize({ width, height: 860 });
      await open(page, view);
      found.push(...(await page.evaluate(measure, { selector: CONTROL, min })).map((x) => `${width}px ${x}`));
    }
    expect(found).toEqual([]);
  });

  test(`${name}: every button changes on hover and does something on click`, async ({ browser }) => {
    test.setTimeout(480_000); // each control gets a fresh page, and the Evals view has about 80
    const dead: string[] = [];
    const BUTTONS = "button:not(:disabled):not([aria-hidden]):not([aria-selected=true]):not([aria-pressed=true]):not([aria-current]):not([aria-checked=true][role=radio]), summary";
    for (let i = 0, total = 1; i < total; i += 1) {
      const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, permissions: ["clipboard-read", "clipboard-write"] });
      const page = await context.newPage();
      let effects = 0;
      await page.addInitScript(() => { window.print = () => { document.documentElement.dataset.printed = "yes"; }; });
      await open(page, view);
      // The header and the side menu are the same on every view of a product: one view tests them.
      const all = (view.shell ? page.locator(BUTTONS) : page.locator(BUTTONS).and(page.locator(":not(aside *, nav *, header:has(nav) *)"))).filter({ visible: true });
      total = await all.count();
      if (i >= total) { await context.close(); break; }
      const button = all.nth(i);
      const label = await button.evaluate((el) => el.getAttribute("aria-label") || (el as HTMLElement).innerText.trim().slice(0, 50));
      const look = () => button.evaluate((el) => [el, ...el.querySelectorAll("*"), el.parentElement!].map((x) => {
        const c = getComputedStyle(x);
        return [c.backgroundColor, c.color, c.borderColor, c.boxShadow, c.textDecorationLine, c.transform, c.filter].join();
      }).join("|"));
      await button.scrollIntoViewIfNeeded();
      await page.mouse.move(0, 0);
      const rest = await look();
      await button.hover();
      await expect.poll(look, { timeout: 1_500 }).not.toBe(rest).catch(() => dead.push(`${label}: no hover`));
      const state = () => page.evaluate(() => [location.href, document.body.innerText, document.activeElement?.tagName, document.documentElement.outerHTML.replace(/ (style|class)="[^"]*"/g, "").length,
        [...document.querySelectorAll("[aria-expanded],[aria-pressed],[aria-selected],[aria-checked],details,dialog,input,textarea,select")].map((e) =>
          ["aria-expanded", "aria-pressed", "aria-selected", "aria-checked", "open"].map((a) => e.getAttribute(a)).join() + ((e as HTMLInputElement).value ?? "") + ((e as HTMLInputElement).type ?? "")).join("|"),
        document.documentElement.dataset.printed].join("\n"));
      const before = await state();
      for (const event of ["request", "download", "popup", "dialog"] as const) page.on(event as "request", () => { effects += 1; });
      await button.click();
      await expect.poll(async () => effects > 0 || await state().catch(() => "moved") !== before, { timeout: 4_000 }).toBe(true).catch(() => dead.push(`${label}: click does nothing`));
      await context.close();
    }
    expect(dead).toEqual([]);
  });
}
