"use client";
import { useEffect, useState } from "react";
import { getJSON, postJSON } from "@/lib/api";

type Notice = { required: boolean; accepted: boolean; version: string; text: string };

/** The notice the account holder must accept while the disclaimer gate is on. */
export function Disclaimer({ user, label, onAccepted }: { user: string; label: string; onAccepted: () => void }) {
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getJSON<Notice>("v1/me/disclaimer", user).then(setNotice).catch((e) => setError(String(e.message)));
  }, [user]);

  async function accept() {
    if (!notice) return;
    setBusy(true);
    setError(null);
    try {
      await postJSON("v1/me/disclaimer", { version: notice.version }, user);
      setDone(true);
      onAccepted();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  if (done || (!error && (!notice?.required || notice.accepted))) return null;
  return (
    <div className="sign">
      {notice && <p>{notice.text}</p>}
      {error && <div className="err" role="alert">{error}</div>}
      {notice && <div className="row">
        <button className="btn primary" disabled={busy || !notice} onClick={(e) => { e.stopPropagation(); accept(); }}>{label}</button>
      </div>}
    </div>
  );
}
