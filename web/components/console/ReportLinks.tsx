"use client";
import { useState } from "react";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import type { Template } from "@/lib/reports";
import { mailText, type MailState, reportLink, when } from "@/lib/workspace";
import { Field, Remove, Say } from "@/components/workspace/Parts";
import { useAction } from "@/components/workspace/useAction";
import { useLoad } from "./useLoad";
import w from "@/components/workspace/workspace.module.css";
import c from "./console.module.css";
import s from "./report.module.css";

type Sent = { link_id: string; patient: string; sent_to: string; expires_at: number; opened: number; opened_at: number | null; locked: boolean };
type Made = { token: string; email: MailState };

/** Sends the report as a link. The person needs the link and the birth date. The report itself is never in the e-mail. */
export function ReportLinks({ patient, template }: { patient: { id: string; name: string } | undefined; template: Template }) {
  const { data, error, reload } = useLoad<{ links: Sent[]; email_ready: boolean }>("v1/org/reports/links", WORKSPACE);
  const [email, setEmail] = useState("");
  const [asked, setAsked] = useState(false);
  const [made, setMade] = useState<Made | null>(null);
  const action = useAction();

  async function send() {
    if (!patient) return;
    const ok = await action.run(async () => setMade(await postJSON<Made>("v1/org/reports/links", { patient: patient.id, email: email.trim(), template, confirm: true }, WORKSPACE)), "The link is ready.");
    setAsked(false);
    if (ok) { setEmail(""); reload(); }
  }
  const status = (x: Sent) => x.locked ? "closed after five wrong birth dates" : x.opened ? `opened ${x.opened} time${x.opened === 1 ? "" : "s"}, last ${when(x.opened_at ?? 0)}` : "not opened yet";

  return (
    <details className={s.head}>
      <summary>Send as a link</summary>
      <form onSubmit={(e) => { e.preventDefault(); setMade(null); setAsked(true); }}>
        <Say message={action.message} />
        <p className={c.muted}>The person opens the link and types the birth date in the record. The message holds no health data.</p>
        <Field label="E-mail of the person" type="email" value={email} required maxLength={200} onChange={(e) => { setEmail(e.target.value); setAsked(false); }} />
        {!asked && <button type="submit" className={c.primary} disabled={!patient || action.busy}>Check and send</button>}
        {asked && patient && (
          <div className={w.invite} role="group" aria-label="Confirm">
            <p>{data?.email_ready ? "Send" : "Make"} a link to the report of <b>{patient.name}</b> for <b>{email.trim()}</b>?</p>
            <div className={w.row}>
              <button type="button" className={c.primary} disabled={action.busy} onClick={() => void send()}>{action.busy ? "Working…" : data?.email_ready ? "Yes, send it" : "Yes, make it"}</button>
              <button type="button" className={c.quiet} onClick={() => setAsked(false)}>No</button>
            </div>
          </div>
        )}
        {made && (
          <div className={w.invite}><p>{mailText(made.email)}</p>
            <label className={c.field}>Report link<input readOnly value={reportLink(window.location.origin, made.token)} onFocus={(e) => e.target.select()} /></label></div>
        )}
      </form>
      {error && <p className={c.error} role="alert">{error}</p>}
      {!!data?.links.length && (
        <ul className={w.list} aria-label="Links that still work">{data.links.map((x) => (
          <li key={x.link_id}><div><b>{x.patient}</b><p>{x.sent_to} · until {when(x.expires_at)} · {status(x)}</p></div>
            <Remove label="Remove" what={`link for ${x.patient}`} busy={action.busy} onRemove={() => void action.run(() => delJSON(`v1/org/reports/links/${x.link_id}`, WORKSPACE), "The link does not work any more.").then((ok) => { if (ok) reload(); })} /></li>))}</ul>
      )}
    </details>
  );
}
