"use client";
import { useState } from "react";
import { joinLink, mailText, type MailState } from "@/lib/workspace";
import type { Message } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

/** Always in the page, so a screen reader hears each new message. */
export function Say({ message }: { message: Message }) {
  return (
    <p role="status" className={message ? (message.bad ? c.error : c.saved) : "sr-only"}>{message?.text}
      {message?.signIn && <> <a href="/auth/login?reauth=1&next=/workspace%3Fview%3Dconnections">Sign in again</a></>}</p>
  );
}

/** A delete that needs a second press. The words say what is lost. */
export function Remove({ label, what, busy, onRemove }: { label: string; what: string; busy: boolean; onRemove: () => void }) {
  const [asked, setAsked] = useState(false);
  if (!asked) return <button type="button" className={c.quiet} aria-label={`${label}: ${what}`} disabled={busy} onClick={() => setAsked(true)}>{label}</button>;
  return (
    <span className={s.sure}>
      <button type="button" className={s.danger} disabled={busy} onClick={() => { setAsked(false); onRemove(); }}>Yes, {label.toLowerCase()}</button>
      <button type="button" className={c.quiet} autoFocus onClick={() => setAsked(false)}>Keep</button>
    </span>
  );
}

export type Invitation = { token: string; email: string; sent: MailState };
/** Shows an invitation link once, and says if Sahay also sends it by e-mail. */
export function InviteLink({ made, onClose }: { made: Invitation; onClose: () => void }) {
  const [copied, setCopied] = useState<"yes" | "no" | null>(null);
  const link = joinLink(window.location.origin, made.token);
  const copy = () => navigator.clipboard.writeText(link).then(() => setCopied("yes"), () => setCopied("no"));
  return (
    <section className={s.invite} aria-label="New invitation link">
      <h3>{made.sent === "queued" ? `The e-mail to ${made.email} is on its way` : `Send this link to ${made.email}`}</h3>
      <p>{mailText(made.sent)} The link works once, for this e-mail address only. You cannot see it again.</p>
      <label className={c.field}>Invitation link<input readOnly value={link} onFocus={(e) => e.target.select()} /></label>
      <div className={s.row}>
        <button type="button" className={c.primary} onClick={() => void copy()}>Copy the link</button>
        <button type="button" className={c.quiet} onClick={onClose}>Done</button>
        <span role="status">{copied === "yes" ? "Copied." : copied === "no" ? "Select the link and copy it yourself." : ""}</span>
      </div>
    </section>
  );
}

/** Shown only when the server can send e-mail. */
export function SendChoice({ ready, on, onChange }: { ready: boolean | undefined; on: boolean; onChange: (on: boolean) => void }) {
  if (!ready) return <p className={c.muted}>E-mail is not set up on this server. You get a link to send yourself.</p>;
  return <label className={s.check}><input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} /> Send the link by e-mail</label>;
}

export function Field({ label, hint, ...input }: { label: string; hint?: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  return <label className={c.field}>{label}<input {...input} />{hint && <span>{hint}</span>}</label>;
}
