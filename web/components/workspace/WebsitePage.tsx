"use client";
import { useState } from "react";
import { postJSON, WORKSPACE } from "@/lib/api";
import { originList, type Widget, widgetCode } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { Field, Say } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

type Saved = { widget: Widget | null; address: string };

export function WebsitePage() {
  const { data, error, reload } = useLoad<Saved>("v1/org/widget", WORKSPACE);
  const action = useAction();
  if (error) return <p className={c.error} role="alert">{error}</p>;
  if (!data) return <p className={c.muted} role="status">Reading the settings…</p>;
  const save = async (body: Pick<Widget, "origins" | "enabled" | "daily_limit">) => {
    if (await action.run(() => postJSON("v1/org/widget", body, WORKSPACE), body.enabled ? "Saved. The chat is on." : "Saved. The chat is off.")) reload();
  };
  return (
    <>
      <Say message={action.message} />
      <p className={c.muted}>Everybody can use this chat, so it knows nobody. It answers from your approved documents only. It has no patient record, it books nothing and it keeps no question. An emergency always gets its fixed answer.</p>
      <Form key={JSON.stringify(data.widget && [data.widget.origins, data.widget.enabled, data.widget.daily_limit])} saved={data.widget} busy={action.busy} onSave={save} />
      {data.widget && <Code code={widgetCode(data.address, data.widget.key)} widget={data.widget} />}
    </>
  );
}

function Form({ saved, busy, onSave }: { saved: Widget | null; busy: boolean; onSave: (body: Pick<Widget, "origins" | "enabled" | "daily_limit">) => Promise<void> }) {
  const [sites, setSites] = useState(saved?.origins.join("\n") ?? "");
  const [on, setOn] = useState(saved?.enabled ?? false);
  const [limit, setLimit] = useState(String(saved?.daily_limit ?? 500));
  return (
    <form className={s.form} aria-label="Website chat" onSubmit={(e) => { e.preventDefault(); void onSave({ origins: originList(sites), enabled: on, daily_limit: Number(limit) }); }}>
      <label className={c.field}>Your websites
        <textarea rows={3} value={sites} spellCheck={false} placeholder="https://www.example.com" onChange={(e) => setSites(e.target.value)} />
        <span>One on each line. The chat opens on these websites only. Write www and non-www as two lines.</span></label>
      <Field label="Questions a day" type="number" inputMode="numeric" min={1} max={20000} required value={limit} hint="Each question can use your AI model, from the same daily AI limit as your patients. Start with a small number. After it the chat asks people to contact you." onChange={(e) => setLimit(e.target.value)} />
      <label className={s.check}><input type="checkbox" checked={on} onChange={(e) => setOn(e.target.checked)} /> The chat is on</label>
      <button type="submit" className={c.primary} disabled={busy || (on && !originList(sites).length)}>Save</button>
    </form>
  );
}

function Code({ code, widget }: { code: string; widget: Widget }) {
  const [copied, setCopied] = useState<"yes" | "no" | null>(null);
  return (
    <section className={s.form} aria-labelledby="widget-code">
      <h2 id="widget-code">Put it on your website</h2>
      <label className={c.field}>Add this line before the end of the page<textarea readOnly rows={3} value={code} onFocus={(e) => e.target.select()} /></label>
      <div className={s.row}>
        <button type="button" className={c.quiet} onClick={() => void navigator.clipboard.writeText(code).then(() => setCopied("yes"), () => setCopied("no"))}>Copy</button>
        <span role="status">{copied === "yes" ? "Copied." : copied === "no" ? "Select the text and copy it yourself." : ""}</span>
      </div>
      <p className={c.muted}>{widget.enabled ? `On. ${widget.used_today} of ${widget.daily_limit} questions used today.` : "Off. The line on your website shows a button, but the chat says that it is not available."}</p>
    </section>
  );
}
