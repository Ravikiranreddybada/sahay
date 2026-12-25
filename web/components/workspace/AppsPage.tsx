"use client";
import { useState } from "react";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import { actionLines, type AppAction, type AppAnswer, type MyApps, trimHistory, type Turn, when } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { MyQuestions } from "./MyQuestions";
import { Remove, Say } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

/** A staff member signs in to their own apps, asks about them, and decides on each prepared message. */
export function AppsPage() {
  const { data, error, reload } = useLoad<MyApps>("v1/org/apps", WORKSPACE);
  const action = useAction();
  const signIn = (id: string) => action.run(async () => {
    const { url } = await postJSON<{ url: string }>(`v1/org/apps/${id}/sign-in`, {}, WORKSPACE);
    window.location.assign(url);
  }, "Opening the sign-in page…");
  const signOut = async (id: string, name: string) => {
    if (await action.run(() => delJSON(`v1/org/apps/${id}/sign-in`, WORKSPACE), `You are signed out of ${name} here.`)) reload();
  };
  if (error) return <p className={c.error} role="alert">{error}</p>;
  if (!data) return <p className={c.muted} role="status">Reading your apps…</p>;
  if (!data.apps.length) return <p className={c.empty}>No app is on yet. An owner can switch on Slack, Gmail and Google Calendar under Connections.</p>;
  const ready = data.apps.some((a) => a.signed_in);
  return (
    <>
      <Say message={action.message} />
      <p className={c.muted}>You sign in with your own account. Your colleagues do not see your messages here.</p>
      <ul className={s.list} aria-label="Your apps">{data.apps.map((a) => (
        <li key={a.id}><div><b>{a.name}</b><p>{a.signed_in ? "Signed in." : "Not signed in."} {a.may_write ? "It can read, and send after you say yes." : "It can only read."}</p></div>
          {a.signed_in
            ? <div className={s.row}><button type="button" className={c.quiet} disabled={action.busy} onClick={() => void signIn(a.id)} aria-label={`Sign in to ${a.name} again`}>Sign in again</button>
              <Remove label="Sign out" what={a.name} busy={action.busy} onRemove={() => void signOut(a.id, a.name)} /></div>
            : <button type="button" className={c.primary} disabled={action.busy} onClick={() => void signIn(a.id)}>Sign in to {a.name}</button>}</li>))}</ul>
      {!data.ai && <p className={c.sample}>The assistant needs your organisation&apos;s own AI model. An owner can switch one on under Connections.</p>}
      {data.ai && ready && <Ask />}
      <MyQuestions canAdd={data.ai && ready} />
    </>
  );
}

function Ask() {
  const [turns, setTurns] = useState<(Turn & { used?: string[] })[]>([]);
  const [text, setText] = useState("");
  const [waiting, setWaiting] = useState<AppAction | null>(null);
  const ask = useAction();
  const send = async () => {
    const message = text.trim();
    let got: AppAnswer | null = null;
    if (!await ask.run(async () => { got = await postJSON<AppAnswer>("v1/org/apps/ask", { message, history: trimHistory(turns) }, WORKSPACE); }, "")) return;
    const { answer, used, action } = got as unknown as AppAnswer;
    setTurns((t) => [...t, { role: "user", text: message }, { role: "assistant", text: answer || "I prepared this for you. Read it, then decide.", used }]);
    setWaiting(action);
    setText("");
  };
  const decide = async (approve: boolean) => {
    if (!waiting) return;
    let said = "";
    const ok = await ask.run(async () => { said = (await postJSON<{ text: string }>(`v1/org/apps/actions/${waiting.id}`, { approve }, WORKSPACE)).text; }, "");
    setWaiting(null);
    if (ok) setTurns((t) => [...t, { role: "assistant", text: said }]);
  };
  return (
    <section aria-labelledby="ask-apps">
      <h2 id="ask-apps" className={c.sub}>Ask about your messages and your calendar</h2>
      <div className={s.talk} role="log" aria-label="Answers">{turns.map((t, i) => (
        <div key={i} data-role={t.role}><b>{t.role === "user" ? "You" : "Sahay"}</b><p>{t.text}</p>{!!t.used?.length && <small>Looked in {[...new Set(t.used.map((u) => u.split(":")[0]))].join(", ")}</small>}</div>))}</div>
      {waiting && <Decision action={waiting} busy={ask.busy} onDecide={decide} />}
      <Say message={ask.message?.bad ? ask.message : null} />
      <form className={s.form} onSubmit={(e) => { e.preventDefault(); void send(); }}>
        <label className={c.field}>Your question<textarea rows={3} maxLength={2000} value={text} required onChange={(e) => setText(e.target.value)} />
          <span>For example: What did the pharmacy team write today? Your AI provider reads the messages that match.</span></label>
        <button type="submit" className={c.primary} disabled={ask.busy || !text.trim()}>{ask.busy && !waiting ? "Looking…" : "Ask"}</button>
      </form>
    </section>
  );
}

/** Shows word for word what will leave. The server runs its own saved copy, not what this page sends back. */
function Decision({ action, busy, onDecide }: { action: AppAction; busy: boolean; onDecide: (approve: boolean) => Promise<void> }) {
  return (
    <section className={s.invite} aria-label={action.title}>
      <h3>{action.title}</h3>
      <dl className={s.exact}>{actionLines(action.args).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      {!!action.not_from_you.length && <p className={s.bad}>You did not type this address: {action.not_from_you.join(", ")}. Check that it is right.</p>}
      <div className={s.row}>
        <button type="button" className={c.primary} disabled={busy} onClick={() => void onDecide(true)}>{busy ? "Working…" : "Yes, do it"}</button>
        <button type="button" className={c.quiet} disabled={busy} onClick={() => void onDecide(false)}>No</button>
        <span>Waits until {when(action.expires_at)}.</span>
      </div>
    </section>
  );
}
