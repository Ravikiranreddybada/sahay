// Read by proxy.ts, so it imports nothing.
const LIVE_PAGE = /^\/(?:workspace|join|report|connected)$|^\/(?:auth|_next)\/|\.[a-z0-9]+$/i;
/** On a live deployment there is no demo: a page that is not part of the workspace goes there. */
export const liveDestination = (path: string): string | null => (LIVE_PAGE.test(path) ? null : "/workspace");
