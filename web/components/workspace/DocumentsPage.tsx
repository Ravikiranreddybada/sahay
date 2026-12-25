"use client";
import { useState } from "react";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import type { Org } from "@/lib/orgs";
import { QuestionTest } from "@/components/console/Panels";
import { useLoad } from "@/components/console/useLoad";
import { Field, Remove, Say } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

type Doc = { doc_id: string; title: string; body: string; status: "draft" | "approved"; version: number; review_by: string };
const DAY_MS = 86_400_000;
const dayFrom = (days: number) => new Date(Date.now() + days * DAY_MS).toISOString().slice(0, 10);

/** Staff write a draft; an owner or an admin reads it and approves it. Only approved text can be in an answer. */
export function DocumentsPage({ org }: { org: Org }) {
  const { data, error, reload } = useLoad<{ documents: Doc[]; can_approve: boolean }>("v1/org/documents", WORKSPACE);
  const action = useAction();
  const act = async (work: () => Promise<unknown>, done: string) => { const ok = await action.run(work, done); if (ok) reload(); return ok; };
  const today = dayFrom(0);
  return (
    <>
      <Say message={action.message} />
      {error && <p className={c.error} role="alert">{error}</p>}
      {!data && !error && <p className={c.muted} role="status">Reading the documents…</p>}
      {data && !data.documents.length && <p className={c.empty}>No documents yet. Until you approve one, the assistant says that it does not know.</p>}
      {!!data?.documents.length && (
        <ul className={s.list}>{data.documents.map((d) => (
          <li key={d.doc_id}>
            <details><summary><b>{d.title}</b> <span className={s.tag} data-state={d.status === "approved" ? "on" : "draft"}>{d.status === "approved" ? "Approved" : "Draft"}</span>
              <span className={d.review_by < today ? s.late : undefined}>{d.review_by < today ? "Review is late: " : "Review by "}{d.review_by}</span></summary>
              <p className={s.body}>{d.body}</p></details>
            {data.can_approve && (
              <div className={s.row}>
                {d.status === "draft" && <button type="button" className={c.primary} aria-label={`Approve ${d.title}`} disabled={action.busy} onClick={() => void act(() => postJSON(`v1/org/documents/${d.doc_id}/approve`, {}, WORKSPACE), "Approved. Answers can use it now.")}>Approve</button>}
                <Remove label="Delete" what={d.title} busy={action.busy} onRemove={() => void act(() => delJSON(`v1/org/documents/${d.doc_id}`, WORKSPACE), "Deleted. No answer can use it.")} />
              </div>
            )}
          </li>))}</ul>
      )}
      <AddDocument busy={action.busy} onAdd={(doc) => act(() => postJSON("v1/org/documents", doc, WORKSPACE), "Saved as a draft. An owner or an admin approves it.")} />
      <h2 className={c.sub}>Test a question</h2>
      <QuestionTest org={org} />
    </>
  );
}

function AddDocument({ busy, onAdd }: { busy: boolean; onAdd: (doc: { title: string; body: string; review_by: string }) => Promise<boolean> }) {
  const blank = { title: "", body: "", review_by: dayFrom(180) };
  const [doc, setDoc] = useState(blank);
  return (
    <form className={s.form} aria-label="Add a document" onSubmit={async (e) => { e.preventDefault(); if (await onAdd(doc)) setDoc(blank); }}>
      <h2 className={c.sub}>Add a document</h2>
      <Field label="Title" value={doc.title} required minLength={3} maxLength={120} onChange={(e) => setDoc({ ...doc, title: e.target.value })} />
      <label className={c.field}>Text<textarea rows={8} value={doc.body} required minLength={20} onChange={(e) => setDoc({ ...doc, body: e.target.value })} /><span>Paste the text that patients may read. Do not put patient data in it.</span></label>
      <Field label="Review by" type="date" value={doc.review_by} required min={dayFrom(1)} max={dayFrom(3 * 365)} onChange={(e) => setDoc({ ...doc, review_by: e.target.value })} />
      <button type="submit" className={c.primary} aria-busy={busy} disabled={busy || doc.title.trim().length < 3 || doc.body.trim().length < 20}>{busy ? "Saving…" : "Save as a draft"}</button>
    </form>
  );
}
