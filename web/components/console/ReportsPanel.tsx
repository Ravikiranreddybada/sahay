"use client";
import { useEffect, useState } from "react";
import { delJSON, inOrg, postJSON } from "@/lib/api";
import type { Org } from "@/lib/orgs";
import { moved, sameTemplate, toggled, type Report, type ReportSetup, type Template } from "@/lib/reports";
import { ReportSheet } from "./ReportSheet";
import { useLoad } from "./useLoad";
import c from "./console.module.css";
import s from "./report.module.css";

const text = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function ReportsPanel({ org }: { org: Org }) {
  const { data, error, reload } = useLoad<ReportSetup>("v1/org/reports", inOrg("ops", org.id));
  if (error) return <p className={c.error} role="alert">{error} <button type="button" onClick={reload}>Try again</button></p>;
  if (!data) return <p className={c.muted} role="status">Reading the report…</p>;
  return <Editor org={org} setup={data} />;
}

function Editor({ org, setup }: { org: Org; setup: ReportSetup }) {
  const as = inOrg("ops", org.id);
  const [template, setTemplate] = useState(setup.template);
  const [saved, setSaved] = useState(setup.template);
  const [patient, setPatient] = useState(setup.patients[0].id);
  const [message, setMessage] = useState<{ bad: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const preview = usePreview(as, patient, template);
  const changed = !sameTemplate(template, saved);
  const change = (next: Partial<Template>) => { setMessage(null); setTemplate((t) => ({ ...t, ...next })); };

  async function store(work: () => Promise<{ template: Template }>, done: string) {
    setBusy(true);
    try {
      const { template: now } = await work();
      setTemplate(now);
      setSaved(now);
      setMessage({ bad: false, text: done });
    } catch (e) {
      setMessage({ bad: true, text: text(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={s.editor}>
      <form className={s.choices} onSubmit={(e) => { e.preventDefault(); void store(() => postJSON("v1/org/reports/template", template, as), "Saved. The next report uses it."); }}>
        <Sections setup={setup} chosen={template.sections} onChange={(sections) => change({ sections })} />
        <Pick label="Language" value={template.language} options={setup.languages} onPick={(v) => change({ language: v as Template["language"] })} />
        <Pick label="Reader" value={template.reader} options={setup.readers} onPick={(v) => change({ reader: v as Template["reader"] })} />
        <p className={c.muted}>Always on: {setup.locked.join(", ").toLowerCase()}.</p>
        <div className={s.actions}>
          <button type="submit" className={c.primary} disabled={busy || !changed}>{busy ? "Saving…" : "Save the report"}</button>
          <button type="button" className={c.quiet} disabled={busy || (sameTemplate(template, setup.default) && !changed)}
            onClick={() => void store(() => delJSON("v1/org/reports/template", as), "Back to the default report.")}>Undo</button>
        </div>
        <p role="status" className={message ? (message.bad ? c.error : c.saved) : "sr-only"}>{message?.text}</p>
      </form>
      <div className={s.preview}>
        <div className={s.bar}>
          <Pick label="Demo patient" value={patient} options={Object.fromEntries(setup.patients.map((p) => [p.id, p.name]))} onPick={setPatient} />
          <button type="button" className={c.quiet} disabled={!preview.report} onClick={() => window.print()}>Print or save as PDF</button>
        </div>
        {preview.error && <p className={c.error} role="alert">{preview.error}</p>}
        <div aria-busy={preview.busy}>{preview.report ? <ReportSheet report={preview.report} /> : !preview.error && <p className={c.muted} role="status">Making the report…</p>}</div>
      </div>
    </div>
  );
}

/** Makes the report again after each choice. An old answer never replaces a newer one. */
function usePreview(as: string, patient: string, template: Template) {
  const [state, setState] = useState<{ report: Report | null; error: string | null; busy: boolean }>({ report: null, error: null, busy: true });
  useEffect(() => {
    let left = false;
    setState((x) => ({ ...x, busy: true, error: null }));
    postJSON<Report>("v1/org/reports/build", { patient, template }, as)
      .then((report) => { if (!left) setState({ report, error: null, busy: false }); })
      .catch((e) => { if (!left) setState({ report: null, error: text(e), busy: false }); });
    return () => { left = true; };
  }, [as, patient, template]);
  return state;
}

function Pick({ label, value, options, onPick }: { label: string; value: string; options: Record<string, string>; onPick: (v: string) => void }) {
  return (
    <label className={s.pick}>{label}
      <select value={value} onChange={(e) => onPick(e.target.value)}>{Object.entries(options).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select>
    </label>
  );
}

function Sections({ setup, chosen, onChange }: { setup: ReportSetup; chosen: string[]; onChange: (next: string[]) => void }) {
  const byId = new Map(setup.sections.map((x) => [x.id, x]));
  const rows = [...chosen.flatMap((id) => byId.get(id) ?? []), ...setup.sections.filter((x) => !chosen.includes(x.id))];
  return (
    <fieldset className={s.sections}>
      <legend>Sections, in print order</legend>
      <ul>
        {rows.map((x) => {
          const at = chosen.indexOf(x.id), on = at >= 0;
          return (
            <li key={x.id} data-on={on}>
              <label><input type="checkbox" checked={on} disabled={on ? chosen.length === 1 : !x.available} onChange={() => onChange(toggled(chosen, x.id))} />
                <span><b>{x.title}</b><small>{x.available ? x.summary : "Needs an agent that is off."}</small></span></label>
              {on && (
                <span className={s.move}>
                  <button type="button" aria-label={`Move ${x.title} up`} disabled={at === 0} onClick={() => onChange(moved(chosen, x.id, -1))}>↑</button>
                  <button type="button" aria-label={`Move ${x.title} down`} disabled={at === chosen.length - 1} onClick={() => onChange(moved(chosen, x.id, 1))}>↓</button>
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </fieldset>
  );
}
