/**
 * The free API server sleeps when nobody uses it, and takes about a minute to start. The login page calls
 * this when it opens, so the server is starting while the person types or signs in with Google.
 */
export const SLOW_AFTER_MS = 3000;

export async function wakeServer(onSlow: (slow: boolean) => void, fetcher: typeof fetch = fetch): Promise<void> {
  const timer = setTimeout(() => onSlow(true), SLOW_AFTER_MS);
  try {
    await fetcher("/api/healthz", { cache: "no-store" });
  } catch {
    // Only a wake-up call. The real request reports its own error.
  } finally {
    clearTimeout(timer);
    onSlow(false);
  }
}
