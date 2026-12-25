"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { getJSON, postJSON } from "@/lib/api";

type Notice = { required: boolean; accepted: boolean; version: string; text: string };

/** The header and held turn share the account's notice and in-flight acceptance. */
export function useDisclaimer(user: string) {
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const lookup = useRef(0);
  const accepting = useRef(false);

  const refresh = useCallback(async () => {
    if (accepting.current) return;
    const id = ++lookup.current;
    try {
      const current = await getJSON<Notice>("v1/me/disclaimer", user);
      if (id === lookup.current) {
        setNotice(current);
        setError(null);
      }
    } catch (e) {
      if (id === lookup.current) setError(e instanceof Error ? e.message : String(e));
    }
  }, [user]);

  useEffect(() => {
    void refresh();
    return () => { lookup.current++; };
  }, [refresh]);

  async function accept() {
    if (!notice || accepting.current) return;
    accepting.current = true;
    lookup.current++; // A lookup started before acceptance cannot undo it.
    setBusy(true);
    setError(null);
    try {
      await postJSON("v1/me/disclaimer", { version: notice.version }, user);
      setNotice({ ...notice, accepted: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      accepting.current = false;
      setBusy(false);
    }
  }

  return { notice, busy, error, refresh, accept };
}

export function Disclaimer({ state, label, reloadLabel }: { state: ReturnType<typeof useDisclaimer>; label: string; reloadLabel: string }) {
  const { notice, busy, error, accept, refresh } = state;
  const required = notice?.required && !notice.accepted;
  if (!required && !error) return null;
  return (
    <div className="sign">
      {required && <p>{notice.text}</p>}
      {error && <div className="err" role="alert">{error}</div>}
      {required && (
        <button className="btn primary" aria-busy={busy} disabled={busy} onClick={(e) => { e.stopPropagation(); void accept(); }}>{label}</button>
      )}
      {error && (
        <button className="btn ghost" disabled={busy} onClick={(e) => { e.stopPropagation(); void refresh(); }}>{reloadLabel}</button>
      )}
    </div>
  );
}
