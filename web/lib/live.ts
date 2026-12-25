// Read by proxy.ts, so it imports nothing.
const LIVE_PAGE = /^\/(?:workspace|join|report|connected)$|^\/(?:auth|_next|widget)\/|\.[a-z0-9]+$/i;
/** On a live deployment there is no demo: a page that is not part of the workspace goes there. */
export const liveDestination = (path: string): string | null => (LIVE_PAGE.test(path) ? null : "/workspace");

/** The key of the website chat in an address, or null for every other page. */
export const widgetKey = (path: string): string | null => /^\/widget\/(wk_[\w-]{20,40})$/.exec(path)?.[1] ?? null;

const ORIGIN = /^https:\/\/[a-z0-9-]+(?:\.[a-z0-9-]+)+(?::\d{1,5})?$/;
/** Which websites may show a page. The list comes from the API and goes into a security header, so each entry is checked again. */
export function frameAncestors(origins: unknown): string {
  const good = Array.isArray(origins) ? origins.filter((o): o is string => typeof o === "string" && ORIGIN.test(o)) : [];
  return good.length ? `frame-ancestors ${good.join(" ")}` : "frame-ancestors 'none'";
}
