/** The chosen view lives in the address, so that refresh, Back and a shared link all open the same place. */
export function readParam(key: string): string | null {
  return typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get(key);
}

/** The address with `key` set, or without it when the value is null. Pure, so that a test can check it. */
export function withParam(address: string, key: string, value: string | null): string {
  const url = new URL(address);
  if (value) url.searchParams.set(key, value);
  else url.searchParams.delete(key);
  return `${url.pathname}${url.search}${url.hash}`;
}

/** Adds one step to the browser history. Does nothing when the address already says so. */
export function writeParam(key: string, value: string | null): void {
  if (readParam(key) === value) return;
  window.history.pushState(null, "", withParam(window.location.href, key, value));
}
