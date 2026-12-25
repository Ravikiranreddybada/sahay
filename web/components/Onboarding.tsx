"use client";
import { useState } from "react";
import { postJSON } from "@/lib/api";

/** For an email demo account: fill it with sample records, or add a parent or child. */
export function Onboarding({ user, empty, onChange }: { user: string; empty: boolean; onChange: () => void }) {
  const [name, setName] = useState("");
  const [relation, setRelation] = useState("child");
  const [born, setBorn] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function act(path: string, body: unknown, done: string) {
    setBusy(true);
    setErr(null);
    setNote(null);
    try {
      await postJSON(path, body, user);
      setNote(done);
      setName("");
      setBorn("");
      onChange();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="block" aria-label="Your records">
      <h3 className="section-head">Your records and family</h3>
      {note && <p className="notice" role="status">{note}</p>}
      {err && <div className="err" role="alert">{err}</div>}
      {empty && (
        <p className="consent-ask">
          <button className="btn primary" aria-busy={busy} disabled={busy} onClick={() => act("v1/me/sample-records", {}, "Sample records added. Ask about order ORD-1042 in the chat.")}>Add sample records</button>
          <span className="muted small">A synthetic family with orders, a claim, medicines and lab results.</span>
        </p>
      )}
      <form className="consent-ask" onSubmit={(e) => { e.preventDefault(); act("v1/me/family", { name, relation, born }, `${name} added.`); }}>
        <input className="select" aria-label="Family member's name" placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required />
        <select className="select" aria-label="Relation" value={relation} onChange={(e) => setRelation(e.target.value)}>
          <option value="child">Child</option>
          <option value="father">Father</option>
          <option value="mother">Mother</option>
        </select>
        <label className="small">Born <input className="select" type="date" aria-label="Date of birth" value={born} onChange={(e) => setBorn(e.target.value)} required /></label>
        <button className="btn" aria-busy={busy} disabled={busy}>Add family member</button>
      </form>
      <p className="fineprint">Enter made-up details only. A child gets upcoming doses from a sample schedule. A parent&apos;s records stay closed until they give consent.</p>
    </section>
  );
}
