"use client";
import { useState } from "react";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import type { Org } from "@/lib/orgs";
import { canManage, type MailState } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { Field, type Invitation, InviteLink, Remove, Say, SendChoice } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

type Patient = { patient_id: string; name: string; record_ref: string; access: "joined" | "invited" | "none" };
type Match = { record_ref: string; name: string; birth_date: string | null; sex: string | null; numbers: string[] };
const ACCESS: Record<Patient["access"], string> = { joined: "Has a sign-in", invited: "Invitation open", none: "No sign-in" };

/** A person compares the record and confirms it. Nothing is matched by name, and nothing is matched by itself. */
export function PatientsPage({ org }: { org: Org }) {
  const { data, error, reload } = useLoad<{ patients: Patient[]; email_ready: boolean }>("v1/org/patients", WORKSPACE);
  const [number, setNumber] = useState("");
  const [found, setFound] = useState<Match[] | null>(null);
  const [inviting, setInviting] = useState<string | null>(null);
  const [made, setMade] = useState<Invitation | null>(null);
  const action = useAction();

  const find = () => { setFound(null); return action.run(async () => setFound((await postJSON<{ matches: Match[] }>("v1/org/patients/find", { number: number.trim() }, WORKSPACE)).matches), "The search is finished."); };
  async function add(match: Match) {
    if (!await action.run(() => postJSON("v1/org/patients", { record_ref: match.record_ref, confirm: true }, WORKSPACE), `${match.name} is added.`)) return;
    setFound(null);
    setNumber("");
    reload();
  }
  async function invite(patient: Patient, email: string, send: boolean) {
    const ok = await action.run(async () => {
      const made = await postJSON<{ token: string; email: MailState }>(`v1/org/patients/${patient.patient_id}/invitation`, { email, send }, WORKSPACE);
      setMade({ token: made.token, email, sent: made.email });
    }, `The invitation for ${patient.name} is ready.`);
    if (ok) { setInviting(null); reload(); }
  }

  return (
    <>
      <Say message={action.message} />
      {made && <InviteLink made={made} onClose={() => setMade(null)} />}
      <form className={c.search} onSubmit={(e) => { e.preventDefault(); void find(); }}>
        <Field label="Hospital number of the patient" value={number} required minLength={2} maxLength={120} autoComplete="off" onChange={(e) => { setNumber(e.target.value); setFound(null); }} />
        <button type="submit" className={c.primary} aria-busy={action.busy} disabled={action.busy || number.trim().length < 2}>{action.busy ? "Working…" : "Find"}</button>
      </form>
      <p className={c.muted}>Each search is written in the access record. You cannot search by name.</p>
      {found && !found.length && <p className={c.empty}>The record system has no patient with this number.</p>}
      {!!found?.length && (
        <section aria-label="Records found"><h2 className={c.sub}>Compare before you add</h2>
          {found.length > 1 && <p className={c.sample}>More than one record has this number. Check with the patient which one is right.</p>}
          <ul className={s.list}>{found.map((m) => (
            <li key={m.record_ref}><dl className={s.facts}>
              <div><dt>Name</dt><dd>{m.name}</dd></div><div><dt>Birth date</dt><dd>{m.birth_date || "not given"}</dd></div>
              <div><dt>Sex</dt><dd>{m.sex || "not given"}</dd></div><div><dt>Numbers</dt><dd>{m.numbers.join(", ") || "none"}</dd></div></dl>
              <button type="button" className={c.primary} disabled={action.busy} onClick={() => void add(m)}>This is the right person. Add</button></li>))}</ul></section>
      )}
      <h2 className={c.sub}>Patients</h2>
      {error && <p className={c.error} role="alert">{error}</p>}
      {!data && !error && <p className={c.muted} role="status">Reading the patients…</p>}
      {data && !data.patients.length && <p className={c.empty}>No patients yet. Find one by hospital number.</p>}
      {!!data?.patients.length && (
        <ul className={s.list} aria-label="Patients">{data.patients.map((p) => (
          <li key={p.patient_id}>
            <div><b>{p.name}</b><p>Record {p.record_ref} · {ACCESS[p.access]}</p>
              {inviting === p.patient_id && <InviteForm name={p.name} busy={action.busy} ready={data.email_ready} onInvite={(email, send) => void invite(p, email, send)} onCancel={() => setInviting(null)} />}</div>
            <div className={s.row}>
              {p.access !== "joined" && inviting !== p.patient_id && <button type="button" className={c.quiet} aria-label={`Invite ${p.name}`} onClick={() => setInviting(p.patient_id)}>{p.access === "invited" ? "New invitation" : "Invite"}</button>}
              {canManage(org) && <Remove label="Remove" what={p.name} busy={action.busy} onRemove={() => void action.run(() => delJSON(`v1/org/patients/${p.patient_id}`, WORKSPACE), `${p.name} is removed. The hospital's own record did not change.`).then((ok) => { if (ok) reload(); })} />}
            </div>
          </li>))}</ul>
      )}
    </>
  );
}

function InviteForm({ name, busy, ready, onInvite, onCancel }: { name: string; busy: boolean; ready: boolean; onInvite: (email: string, send: boolean) => void; onCancel: () => void }) {
  const [email, setEmail] = useState("");
  const [send, setSend] = useState(true);
  return (
    <form className={s.inline} onSubmit={(e) => { e.preventDefault(); onInvite(email.trim(), ready && send); }}>
      <Field label={`E-mail of ${name}`} type="email" hint="Check the address with the patient. It gives access to the records." value={email} required maxLength={200} autoFocus onChange={(e) => setEmail(e.target.value)} />
      <SendChoice ready={ready} on={send} onChange={setSend} />
      <div className={s.row}><button type="submit" className={c.primary} aria-busy={busy} disabled={busy}>{ready && send ? "Send the invitation" : "Make the link"}</button><button type="button" className={c.quiet} onClick={onCancel}>Cancel</button></div>
    </form>
  );
}
