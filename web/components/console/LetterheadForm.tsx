"use client";
import { useState } from "react";
import { Field, Say } from "@/components/workspace/Parts";
import { useAction } from "@/components/workspace/useAction";
import { type As, postJSON } from "@/lib/api";
import { readLogo } from "@/lib/logo";
import type { Letterhead } from "@/lib/reports";
import c from "./console.module.css";
import w from "@/components/workspace/workspace.module.css";
import s from "./report.module.css";

type Line = { id: Exclude<keyof Letterhead, "logo">; label: string; hint?: string; max: number };
const PLACE: Line[] = [
  { id: "address", label: "Address", max: 200 }, { id: "phone", label: "Phone", max: 60 }, { id: "email", label: "E-mail", max: 120 },
  { id: "website", label: "Website", max: 120 },
  { id: "registration", label: "Registration line", hint: "Printed as you type it. Sahay does not check it.", max: 120 },
];
const SIGNER: Line[] = [
  { id: "signatory", label: "Who signs", max: 80 }, { id: "signatory_title", label: "Title and degree", max: 100 },
  { id: "signatory_registration", label: "Registration no. of the signer", max: 60 }, { id: "footer", label: "Last line of the report", max: 200 },
];

/** What the organisation prints around its reports. The sheet beside it follows each key. */
export function LetterheadForm({ as, head, maySave, onChange }: { as: As; head: Letterhead; maySave: boolean; onChange: (next: Letterhead) => void }) {
  const [saved, setSaved] = useState(head);
  const [problem, setProblem] = useState("");
  const action = useAction();
  const changed = JSON.stringify(saved) !== JSON.stringify(head);
  const set = (part: Partial<Letterhead>) => { action.clear(); onChange({ ...head, ...part }); };
  const lines = (rows: Line[]) => rows.map(({ id, label, hint, max }) => (
    <Field key={id} label={label} hint={hint} value={head[id]} maxLength={max} disabled={!maySave} onChange={(e) => set({ [id]: e.target.value })} />));

  async function pick(input: HTMLInputElement) {
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    try {
      set({ logo: await readLogo(file) });
      setProblem("");
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "This picture cannot be read.");
    }
  }
  return (
    <details className={s.head}>
      <summary>Letterhead and sign-off</summary>
      <form onSubmit={(e) => { e.preventDefault(); void action.run(async () => {
        const { letterhead } = await postJSON<{ letterhead: Letterhead }>("v1/org/reports/letterhead", head, as);
        setSaved(letterhead);
        onChange(letterhead);
      }, "Saved. Each report uses it."); }}>
        {!maySave && <p className={c.muted}>An owner or an admin changes this.</p>}
        <div className={s.logo}>
          {/* a picture inside the page, with no address to load */}
          {head.logo && <img src={head.logo} alt="Your logo" />}
          {maySave && <label className={w.file}>{head.logo ? "Change the logo" : "Add a logo"}<input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => void pick(e.target)} /></label>}
          {maySave && head.logo && <button type="button" className={c.quiet} onClick={() => set({ logo: "" })}>Remove</button>}
        </div>
        {problem && <p className={c.error} role="alert">{problem}</p>}
        {lines(PLACE)}
        <h3>Sign-off</h3>
        <p className={c.muted}>The report prints this name under an empty line. Sahay never signs for a person.</p>
        {lines(SIGNER)}
        {maySave && <div className={s.actions}>
          <button type="submit" className={c.primary} disabled={action.busy || !changed}>{action.busy ? "Saving…" : "Save the letterhead"}</button>
          <button type="button" className={c.quiet} disabled={action.busy || !changed} onClick={() => { setProblem(""); set(saved); }}>Undo</button>
        </div>}
        <Say message={action.message} />
      </form>
    </details>
  );
}
