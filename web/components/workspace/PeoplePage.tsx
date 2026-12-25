"use client";
import { useState } from "react";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import type { Org } from "@/lib/orgs";
import { type MailState, when } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { Field, type Invitation, InviteLink, Remove, Say, SendChoice } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

type Role = "owner" | "admin" | "staff" | "patient";
type People = {
  people: { person_id: string; name: string; email: string; role: Role; joined_at: number; you: boolean }[];
  email_ready: boolean;
  invitations: { invite_id: string; email: string; name: string; role: Role; expires_at: number }[];
};
const ROLE: Record<Role, string> = {
  owner: "Owner: everything, also keys", admin: "Admin: settings, documents and people", staff: "Staff: patients, reports and requests", patient: "Patient",
};
const senior = (role: Role) => role === "owner" || role === "admin";

export function PeoplePage({ org }: { org: Org }) {
  const { data, error, reload } = useLoad<People>("v1/org/people", WORKSPACE);
  const [made, setMade] = useState<Invitation | null>(null);
  const [form, setForm] = useState({ name: "", email: "", role: "staff" as Role });
  const [send, setSend] = useState(true);
  const action = useAction();
  const owner = org.role === "owner";
  const mayRemove = (role: Role) => owner || !senior(role); // the API checks this again

  async function invite() {
    const ok = await action.run(async () => {
      const { token, email } = await postJSON<{ token: string; email: MailState }>("v1/org/people/invitations", { ...form, send: send && !!data?.email_ready }, WORKSPACE);
      setMade({ token, email: form.email, sent: email });
    }, "The invitation is ready.");
    if (ok) { setForm({ name: "", email: "", role: "staff" }); reload(); }
  }
  const remove = async (path: string, done: string) => { if (await action.run(() => delJSON(path, WORKSPACE), done)) reload(); };

  return (
    <>
      <Say message={action.message} />
      {made && <InviteLink made={made} onClose={() => setMade(null)} />}
      {error && <p className={c.error} role="alert">{error}</p>}
      {!data && !error && <p className={c.muted} role="status">Reading the list…</p>}
      {data && (
        <ul className={s.list} aria-label="People">{data.people.map((p) => (
          <li key={p.person_id}><div><b>{p.name}</b>{p.you && " (you)"}<p>{p.email} · {ROLE[p.role]}</p></div>
            {!p.you && mayRemove(p.role) && <Remove label="Remove" what={p.name} busy={action.busy} onRemove={() => void remove(`v1/org/people/${p.person_id}`, `${p.name} has no access now.`)} />}</li>))}</ul>
      )}
      {!!data?.invitations.length && (
        <><h2 className={c.sub}>Open invitations</h2>
          <ul className={s.list} aria-label="Open invitations">{data.invitations.map((i) => (
            <li key={i.invite_id}><div><b>{i.name}</b><p>{i.email} · {ROLE[i.role]} · until {when(i.expires_at)}</p></div>
              <Remove label="Cancel" what={i.name} busy={action.busy} onRemove={() => void remove(`v1/org/people/invitations/${i.invite_id}`, "The link does not work any more.")} /></li>))}</ul></>
      )}
      <form className={s.form} aria-label="Invite a person" onSubmit={(e) => { e.preventDefault(); void invite(); }}>
        <h2 className={c.sub}>Invite a person</h2>
        <Field label="Name" value={form.name} required minLength={2} maxLength={80} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <Field label="E-mail" type="email" hint="The person must sign in with this address." value={form.email} required maxLength={200} onChange={(e) => setForm({ ...form, email: e.target.value })} />
        <label className={c.field}>Role<select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
          {(owner ? ["staff", "admin", "owner"] as const : ["staff"] as const).map((r) => <option key={r} value={r}>{ROLE[r]}</option>)}</select></label>
        <SendChoice ready={data?.email_ready} on={send} onChange={setSend} />
        <button type="submit" className={c.primary} aria-busy={action.busy} disabled={action.busy}>{data?.email_ready && send ? "Send the invitation" : "Make the invitation link"}</button>
        <p className={c.muted}>Invite a patient under Patients, so that the right record is attached.</p>
      </form>
    </>
  );
}
