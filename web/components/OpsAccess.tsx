"use client";
import { useState } from "react";
import { unlockOps } from "@/lib/api";

/** Public demo: operations screens are read-only and show this visitor's own activity,
 *  until the operations key is entered. */
export function OpsAccess({ onUnlocked }: { onUnlocked: () => void }) {
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function unlock(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await unlockOps(key.trim());
      onUnlocked();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ops-access" role="region" aria-label="Operations access">
      <p><b>Read-only view.</b> Traces and handoffs here are only your own demo activity.</p>
      <form className="row" onSubmit={unlock}>
        <input type="password" className="cell-input" aria-label="Operations key" placeholder="Operations key" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} />
        <button className="btn" aria-busy={busy} disabled={busy || !key.trim()}>Unlock</button>
      </form>
      {error && <p className="err" role="alert">{error}</p>}
    </div>
  );
}
