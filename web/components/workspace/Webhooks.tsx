"use client";
import { useState } from "react";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import { type Webhook, webhookText } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { Field, Remove, Say } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import g from "@/components/console/connections.module.css";
import s from "./workspace.module.css";

type Hooks = { webhooks: Webhook[]; kinds: string[]; can_change: boolean };

/** Tells the client's own systems that something happened. The signing secret is shown once. */
export function Webhooks() {
  const { data, error, reload } = useLoad<Hooks>("v1/org/webhooks", WORKSPACE);
  const [url, setUrl] = useState("");
  const [secret, setSecret] = useState<string | null>(null);
  const action = useAction();
  const act = async (work: () => Promise<unknown>, done: string) => { if (await action.run(work, done)) reload(); };
  const add = () => act(async () => {
    const made = await postJSON<{ secret: string }>("v1/org/webhooks", { url }, WORKSPACE);
    setSecret(made.secret);
    setUrl("");
  }, "Saved. Copy the signing secret now.");
  const test = (id: string) => action.run(async () => {
    const got = await postJSON<{ passed: boolean; detail: string }>(`v1/org/webhooks/${id}/test`, {}, WORKSPACE);
    if (!got.passed) throw new Error(got.detail);
  }, "The address took the test message.");
  return (
    <section className={g.group} aria-labelledby="webhooks">
      <div className={g.head}><div><h2 id="webhooks">Webhooks</h2><p>Sahay tells your own system about a new care request, a refill request or a work report. It sends an id and a time. It sends no name, no medicine and no text.</p></div>
        <p className={g.now} data-on={!!data?.webhooks.length}><b>{data?.webhooks.length ? "On" : "Off"}</b>{data?.webhooks.length ? `${data.webhooks.length} of 3` : "Nothing is sent."}</p></div>
      <Say message={action.message} />
      {error && <p className={c.error} role="alert">{error}</p>}
      {secret && (
        <div className={s.invite} role="group" aria-label="Signing secret">
          <label className={c.field}>Signing secret<input readOnly value={secret} onFocus={(e) => e.target.select()} /><span>Your system uses it to check that a message is from Sahay (Standard Webhooks format). You cannot see it again.</span></label>
          <div><button type="button" className={c.quiet} onClick={() => setSecret(null)}>Done</button></div>
        </div>
      )}
      {data?.webhooks.map((hook) => (
        <div key={hook.hook_id} className={s.saved} role="group" aria-label={hook.url}>
          <div><b className={s.config}>{hook.url}</b><p>{webhookText(hook)}</p></div>
          {data.can_change && <div className={s.row}>
            <button type="button" className={c.quiet} disabled={action.busy} onClick={() => void test(hook.hook_id)}>Send a test</button>
            <Remove label="Delete" what={hook.url} busy={action.busy} onRemove={() => void act(() => delJSON(`v1/org/webhooks/${hook.hook_id}`, WORKSPACE), "The webhook and its secret are deleted.")} />
          </div>}
        </div>
      ))}
      {data?.can_change && data.webhooks.length < 3 && (
        <form className={s.form} aria-label="Add a webhook" onSubmit={(e) => { e.preventDefault(); void add(); }}>
          <Field label="Address of your system" type="url" value={url} required maxLength={500} placeholder="https://hooks.example.com/sahay" onChange={(e) => setUrl(e.target.value)} />
          <button type="submit" className={c.primary} disabled={action.busy || !url.trim()}>Add</button>
        </form>
      )}
    </section>
  );
}
