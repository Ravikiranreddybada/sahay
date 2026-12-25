"use client";
import { useState } from "react";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import { blankForm, type Connection, type Connections, type Group, missingField, type Option, savedKey, when } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { Field, Remove, Say } from "./Parts";
import { KeyFile } from "./KeyFile";
import { useAction } from "./useAction";
import { Webhooks } from "./Webhooks";
import c from "@/components/console/console.module.css";
import g from "@/components/console/connections.module.css";
import s from "./workspace.module.css";

// The page of each service where its owner makes a key.
const KEY_PAGE: Record<string, string> = {
  gemini: "https://aistudio.google.com/apikey", anthropic: "https://platform.claude.com/settings/keys", openfda: "https://open.fda.gov/apis/authentication/",
};

// What a live client gets while nothing is switched on. It never falls back to demo data.
const OFF: Record<string, string> = {
  ai: "The fixed answer engine works without a model.", records: "The assistant has no patient records.",
  medicines: "Interactions are given as not known.", network: "Not available yet.",
  slack: "Staff cannot use Slack here.", gmail: "Staff cannot use Gmail here.", calendar: "Staff cannot use their calendar here.",
};

const STAFF_APPS = new Set(["slack", "gmail", "calendar"]);

/** The owner chooses a service, gives the key, tests it and switches it on. A saved key is never shown again. */
export function ConnectionsPage() {
  const { data, error, reload } = useLoad<Connections>("v1/org/connections", WORKSPACE);
  const [adding, setAdding] = useState<Option | null>(null);
  const action = useAction();
  const act = async (work: () => Promise<unknown>, done: string) => { if (await action.run(work, done)) reload(); };

  async function add(option: Option, config: Record<string, string>, secret: string) {
    let made: Connection | null = null;
    const saved = await action.run(async () => { made = await postJSON<Connection>("v1/org/connections", { provider: option.id, config, secret }, WORKSPACE); },
      "Saved and tested. Switch it on when you are ready.");
    if (!saved) return false;
    setAdding(null);
    reload();
    const tested = made as Connection | null;
    if (tested?.test_status === "failed") await action.run(() => Promise.reject(new Error(`Saved, but the test failed. ${tested.test_detail}`)), "");
    return true;
  }
  if (error) return <p className={c.error} role="alert">{error}</p>;
  if (!data) return <p className={c.muted} role="status">Reading the connections…</p>;
  return (
    <>
      <Say message={action.message} />
      {data.can_change && !!data.connections.length && <p className={c.muted}>To change a key: connect the service again, switch the new one on, then delete the old one.</p>}
      {!data.can_change && <p className={c.sample}>Only an owner can change connections. You can see what is in use.</p>}
      {data.groups.map((group) => (
        <Section key={group.id} group={group} saved={data.connections.filter((x) => x.kind === group.id)}>
          {(conn) => data.can_change && (
            <div className={s.row}>
              <button type="button" className={c.quiet} disabled={action.busy} onClick={() => void act(async () => {
                const now = await postJSON<Connection>(`v1/org/connections/${conn.id}/test`, {}, WORKSPACE);
                if (now.test_status === "failed") { reload(); throw new Error(now.test_detail); }
              }, `${conn.name} works.`)}>Test</button>
              {conn.enabled
                ? <button type="button" className={c.quiet} disabled={action.busy} onClick={() => void act(() => postJSON(`v1/org/connections/${conn.id}/off`, {}, WORKSPACE), `${conn.name} is off.`)}>Switch off</button>
                : <button type="button" className={c.primary} disabled={action.busy || conn.test_status !== "passed"} onClick={() => void act(() => postJSON(`v1/org/connections/${conn.id}/on`, {}, WORKSPACE), STAFF_APPS.has(conn.kind) ? `${conn.name} is on. Staff can sign in to it under Apps.` : `${conn.name} is on. The next answer uses it.`)}>Switch on</button>}
              <Remove label="Delete" what={conn.name} busy={action.busy} onRemove={() => void act(() => delJSON(`v1/org/connections/${conn.id}`, WORKSPACE), `${conn.name} and its key are deleted.`)} />
            </div>
          )}
          {data.can_change && (adding && group.options.some((o) => o.id === adding.id)
            ? <Form key={adding.id} option={adding} redirect={data.redirect} busy={action.busy} onSave={(config, secret) => add(adding, config, secret)} onCancel={() => setAdding(null)} />
            : <ul>{group.options.map((o) => (
              <li key={o.id}><div><b>{o.name}</b><p>{o.what} {o.note}</p></div>
                {o.state === "blocked" ? <span>Not available yet</span>
                  : <button type="button" className={c.quiet} aria-label={`Connect ${o.name}`} onClick={() => { action.clear(); setAdding(o); }}>Connect</button>}</li>))}</ul>)}
        </Section>
      ))}
      <Webhooks />
    </>
  );
}

function Section({ group, saved, children }: { group: Group; saved: Connection[]; children: [(conn: Connection) => React.ReactNode, React.ReactNode] }) {
  const on = saved.find((x) => x.enabled);
  const [actions, rest] = children;
  return (
    <section className={g.group} aria-labelledby={`group-${group.id}`}>
      <div className={g.head}><div><h2 id={`group-${group.id}`}>{group.title}</h2><p>{group.what}</p></div>
        <p className={g.now} data-on={!!on}><b>{on ? "On" : "Off"}</b>{on ? on.name : OFF[group.id]}</p></div>
      {saved.map((conn) => (
        <div key={conn.id} className={s.saved} role="group" aria-label={conn.name}>
          <div><b>{conn.name}</b> <span className={s.tag} data-state={conn.enabled ? "on" : conn.test_status}>{conn.enabled ? "On" : conn.test_status === "failed" ? "Test failed" : "Off"}</span>
            <p>{savedKey(conn)} {conn.test_detail}{conn.tested_at ? ` Tested ${when(conn.tested_at)}.` : ""}</p>
            {!!Object.keys(conn.config).length && <p className={s.config}>{Object.values(conn.config).join(" · ")}</p>}</div>
          {actions(conn)}
        </div>
      ))}
      {rest}
    </section>
  );
}

function Form({ option, redirect, busy, onSave, onCancel }: { option: Option; redirect: string; busy: boolean; onSave: (config: Record<string, string>, secret: string) => Promise<boolean>; onCancel: () => void }) {
  const [form, setForm] = useState(blankForm(option));
  const [secret, setSecret] = useState("");
  const missing = missingField(option, form, secret);
  const set = (id: string) => (value: string) => setForm((f) => ({ ...f, [id]: value }));
  const label = `${option.secret_name}${option.key_optional ? " (optional)" : ""}`;
  const key = { value: secret, required: !option.key_optional, autoComplete: "off", spellCheck: false };
  return (
    <form className={s.form} aria-label={`Connect ${option.name}`} onSubmit={async (e) => { e.preventDefault(); await onSave(form, secret); setSecret(""); }}>
      <h3>Connect {option.name}</h3>
      {option.sign_in === "staff_sign_in" && <Steps option={option} redirect={redirect} />}
      {option.fields.map((f) => f.choices.length
        ? <Select key={f.id} label={f.label} value={form[f.id]} options={f.choices} onPick={set(f.id)} />
        : <Field key={f.id} label={f.label} hint={f.hint} value={form[f.id]} required maxLength={300} onChange={(e) => set(f.id)(e.target.value)} />)}
      {!!option.models.length && (
        <>
          <Select label="Model for short tasks" value={form.fast} options={option.models.map((id) => ({ id, name: id }))} onPick={set("fast")} />
          <Select label="Model for answers" value={form.smart} options={option.models.map((id) => ({ id, name: id }))} onPick={set("smart")} />
        </>
      )}
      {option.sign_in === "signed_token"
        ? <label className={c.field}>{label}<textarea rows={5} {...key} onChange={(e) => setSecret(e.target.value)} /><span>Sahay encrypts it. Nobody can read it back, also not you.</span></label>
        : <Field label={label} type="password" hint="Sahay encrypts it. Nobody can read it back, also not you." {...key} onChange={(e) => setSecret(e.target.value)} />}
      {option.sign_in !== "staff_sign_in" && <KeyFile onKey={setSecret} />}
      {KEY_PAGE[option.id] && <p className={c.muted}>No key yet? <a href={KEY_PAGE[option.id]} target="_blank" rel="noreferrer">Make one at {option.name}</a>.</p>}
      <p className={c.muted}>The test sends no patient data. The connection stays off until you switch it on.</p>
      <div className={s.row}>
        <button type="submit" className={c.primary} aria-busy={busy} disabled={busy || !!missing}>{busy ? "Testing…" : "Save and test"}</button>
        <button type="button" className={c.quiet} disabled={busy} onClick={onCancel}>Cancel</button>
        {missing && <span>Still empty: {missing}</span>}
      </div>
    </form>
  );
}

const APP_PAGE: Record<string, [string, string]> = {
  slack: ["https://api.slack.com/apps", "Slack: Your Apps"], gmail: ["https://console.cloud.google.com/auth/clients", "Google Cloud: Clients"],
  calendar: ["https://console.cloud.google.com/auth/clients", "Google Cloud: Clients"],
};
function Steps({ option, redirect }: { option: Option; redirect: string }) {
  const [url, name] = APP_PAGE[option.id];
  return (
    <ol className={s.steps}>
      <li>Open <a href={url} target="_blank" rel="noreferrer">{name}</a> and make an app for your organisation.</li>
      <li>Add this redirect address: <code>{redirect}</code></li>
      <li>Copy the client ID and the client secret to the fields below.</li>
    </ol>
  );
}

function Select({ label, value, options, onPick }: { label: string; value: string; options: { id: string; name: string }[]; onPick: (v: string) => void }) {
  return <label className={c.field}>{label}<select value={value} onChange={(e) => onPick(e.target.value)}>{options.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select></label>;
}
