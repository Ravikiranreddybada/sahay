"use client";
import { useEffect, useState } from "react";
import { getJSON, postJSON } from "@/lib/api";

type Consent = { consent_id: string; member_id: string; scopes: string; granted_at: string; expires_at: string; revoked: number };
type Receipt = { receipt_id: string; member_id: string; action: string; scopes: string | null; created_at: string };
type Member = { member_id: string; name: string; relation: string };
type Listing = { consents: Consent[]; receipts: Receipt[]; members: Member[]; available: boolean };
type Pending = { request_id: string; sent_to: string; member_id: string };

const SCOPES = ["medications", "labs", "appointments"];
const day = (d: string) => new Date(d).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

/** Family members' consent: see it, stop your own access, or ask with a code sent to the member. */
export function FamilyConsent({ user, onChange }: { user: string; onChange: () => void }) {
  const [data, setData] = useState<Listing | null>(null);
  const [asking, setAsking] = useState<string | null>(null);
  const [scopes, setScopes] = useState<string[]>(SCOPES);
  const [pending, setPending] = useState<Pending | null>(null);
  const [code, setCode] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = () => getJSON<Listing>("v1/consents", user).then(setData).catch((e) => setErr(String(e.message)));
  useEffect(() => {
    setData(null); setAsking(null); setPending(null); setConfirming(null); setNote(null); setErr(null);
    load();
  }, [user]); // eslint-disable-line react-hooks/exhaustive-deps

  async function act(work: () => Promise<void>) {
    setBusy(true);
    setErr(null);
    setNote(null);
    try { await work(); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); } finally { setBusy(false); }
  }
  const changed = async (message: string) => { setNote(message); await load(); onChange(); };
  const stop = (id: string) => act(async () => {
    const r = await postJSON<{ receipt_id: string }>(`v1/consents/${id}/revoke`, {}, user);
    setConfirming(null);
    await changed(`Access stopped. Receipt ${r.receipt_id}.`);
  });
  const request = (member_id: string) => act(async () => {
    const r = await postJSON<{ request_id: string; sent_to: string }>("v1/consents/requests", { member_id, scopes, duration_days: 180 }, user);
    setPending({ ...r, member_id });
    setCode("");
  });
  const verify = () => act(async () => {
    const r = await postJSON<{ receipt_id: string; expires_at: string }>(`v1/consents/requests/${pending!.request_id}/verify`, { code }, user);
    setPending(null);
    setAsking(null);
    await changed(`Access granted until ${day(r.expires_at)}. Receipt ${r.receipt_id}.`);
  });

  if (!data?.members.length) return err ? <div className="err" role="alert">{err}</div> : null;
  const today = new Date().toISOString().slice(0, 10);
  return (
    <section className="block" aria-label="Family access">
      <h3 className="section-head">Family access</h3>
      {note && <p className="notice" role="status">{note}</p>}
      {err && <div className="err" role="alert">{err}</div>}
      {data.members.map((m) => {
        const live = data.consents.find((c) => c.member_id === m.member_id && !c.revoked && c.expires_at.slice(0, 10) >= today);
        return (
          <div key={m.member_id} className="consent-row">
            <p>
              <b>{m.name}</b> <span className="muted">· {m.relation}</span><br />
              {live
                ? <span>Shares {live.scopes.split(",").join(", ")} until {day(live.expires_at)}</span>
                : <span className="muted">Not sharing with you</span>}
            </p>
            {live && (confirming === live.consent_id
              ? <span className="row">
                  <button className="btn" aria-busy={busy} disabled={busy} onClick={() => stop(live.consent_id)}>Yes, stop my access</button>
                  <button className="btn ghost" onClick={() => setConfirming(null)}>Keep</button>
                </span>
              : <button className="btn" onClick={() => setConfirming(live.consent_id)}>Stop my access</button>)}
            {!live && data.available && asking !== m.member_id && (
              <button className="btn" onClick={() => { setAsking(m.member_id); setPending(null); }}>Ask for access</button>
            )}
            {!live && asking === m.member_id && !pending && (
              <form className="consent-ask" onSubmit={(e) => { e.preventDefault(); request(m.member_id); }}>
                {SCOPES.map((s) => (
                  <label key={s}><input type="checkbox" checked={scopes.includes(s)}
                    onChange={() => setScopes((all) => all.includes(s) ? all.filter((x) => x !== s) : [...all, s])} /> {s}</label>
                ))}
                <button className="btn primary" aria-busy={busy} disabled={busy || !scopes.length}>Send a code to {m.name.split(" ")[0]}</button>
              </form>
            )}
            {!live && pending?.member_id === m.member_id && (
              <form className="consent-ask" onSubmit={(e) => { e.preventDefault(); verify(); }}>
                <p className="muted small">A code went to {pending.sent_to}. Ask {m.name.split(" ")[0]} to read it to you if they agree.</p>
                <input className="select" aria-label="Consent code" inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
                <button className="btn primary" aria-busy={busy} disabled={busy || code.length !== 6}>Confirm</button>
              </form>
            )}
          </div>
        );
      })}
      {!data.available && <p className="fineprint">New access needs a code sent to the family member&apos;s phone. No messaging provider is set up here, so it can&apos;t be requested.</p>}
      {!!data.receipts.length && (
        <details>
          <summary>Receipts ({data.receipts.length})</summary>
          <ul className="small">
            {data.receipts.map((r) => (
              <li key={r.receipt_id}><span className="mono">{r.receipt_id}</span> · {r.action} · {day(r.created_at)}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
