"use client";
import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";

const SLOW_AFTER_MS = 3_000;
const RETRY_MS = 4_000;
const GIVE_UP_MS = 120_000;

/**
 * Free hosting puts the API to sleep. Ping it as soon as any page opens, so it is waking while the
 * visitor reads, and say so only when the answer is slow.
 */
export function ServerWake() {
  const onOtherSite = usePathname()?.startsWith("/widget/"); // a visitor of a client's website never hears about our server
  const [state, setState] = useState<"quiet" | "waking" | "down">("quiet");

  useEffect(() => {
    let stopped = false;
    let retry: ReturnType<typeof setTimeout>;
    const controller = new AbortController();
    const slow = setTimeout(() => setState("waking"), SLOW_AFTER_MS);
    const giveUp = setTimeout(() => {
      controller.abort();
      clearTimeout(retry);
      setState("down");
    }, GIVE_UP_MS);
    const ping = async () => {
      const ok = await fetch("/api/readyz", { cache: "no-store", signal: controller.signal }).then((r) => r.ok).catch(() => false);
      if (stopped || controller.signal.aborted) return;
      if (ok) { clearTimeout(slow); clearTimeout(giveUp); setState("quiet"); return; }
      retry = setTimeout(ping, RETRY_MS);
    };
    ping();
    return () => { stopped = true; controller.abort(); clearTimeout(slow); clearTimeout(retry); clearTimeout(giveUp); };
  }, []);

  if (state === "quiet" || onOtherSite) return null;
  return (
    <div className="wake" role="status">
      {state === "waking"
        ? <><span className="wake-dot" aria-hidden />Waking the server. The free demo sleeps when idle, so this can take a minute.</>
        : "The server isn't answering. Please reload in a little while. In an emergency call 112."}
    </div>
  );
}
