"use client";
import { useState } from "react";
import { postForm, postJSON } from "@/lib/api";

type Med = { name: string; strength: string | null; frequency: string | null };
type Lab = { test: string; value: number | null; unit: string | null; ref_low: number | null; ref_high: number | null; date: string | null };
type Rows = { medicines: Med[]; results: Lab[] };
type Draft = { id: string; filename: string; text: string; status: "draft" | "confirmed"; rows?: (Rows & { kind: string }) | null };
type Safety = { duplicates?: { molecule: string; products: string[] }[]; interactions?: { products: string[]; severity: string; effect: string }[]; coverage_note?: string };
type Saved = { status: "confirmed"; medicines_saved?: number; results_saved?: number; results_not_charted?: string[]; safety?: Safety | null };

const MAX_BYTES = 4_000_000;

/** A phone photo is bigger than the upload limit and than a model needs: shrink it first. */
async function shrink(file: File): Promise<File> {
  const image = await createImageBitmap(file);
  const scale = Math.min(1, 1600 / Math.max(image.width, image.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(image.width * scale);
  canvas.height = Math.round(image.height * scale);
  canvas.getContext("2d")!.drawImage(image, 0, 0, canvas.width, canvas.height);
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.85));
  return blob ? new File([blob], file.name.replace(/\.\w+$/, ".jpg"), { type: "image/jpeg" }) : file;
}

const num = (v: string) => (v.trim() === "" || Number.isNaN(Number(v)) ? null : Number(v));

/** Upload a prescription or lab report, check what was read, then save it. */
export function Upload({ user, onSaved }: { user: string; onSaved: () => void }) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [rows, setRows] = useState<Rows | null>(null);
  const [saved, setSaved] = useState<Saved | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function upload(input: HTMLInputElement) {
    let file = input.files?.[0];
    input.value = "";
    if (!file) return;
    setErr(null); setDraft(null); setRows(null); setSaved(null); setBusy(true);
    try {
      if (file.type.startsWith("image/")) file = await shrink(file);
      if (file.size > MAX_BYTES) throw new Error("That file is too large. Please upload a file under 4 MB.");
      const form = new FormData();
      form.set("file", file);
      const next = await postForm<Draft>("v1/health/documents/draft", form, user);
      setDraft(next);
      setRows(next.rows && (next.rows.medicines.length || next.rows.results.length) ? next.rows : null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  async function save() {
    setErr(null); setBusy(true);
    const kept = rows && {
      medicines: rows.medicines.filter((m) => m.name.trim()),
      results: rows.results.filter((r) => r.test.trim()),
    };
    try {
      setSaved(await postJSON<Saved>("v1/health/documents/confirm", { document_id: draft!.id, ...(kept ?? {}) }, user));
      onSaved();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  const med = (i: number, change: Partial<Med>) => setRows((r) => r && { ...r, medicines: r.medicines.map((m, n) => (n === i ? { ...m, ...change } : m)) });
  const lab = (i: number, change: Partial<Lab>) => setRows((r) => r && { ...r, results: r.results.map((x, n) => (n === i ? { ...x, ...change } : x)) });
  const field = (label: string, value: string | number | null, set: (v: string) => void) => (
    <input className="select cell-input" aria-label={label} defaultValue={value ?? ""} onChange={(e) => set(e.target.value)} />
  );

  return (
    <section className="block" aria-label="Add a document">
      <h3 className="section-head">Add a prescription or lab report</h3>
      <p className="muted">A PDF, a photo, or a FHIR bundle (.json) from another health system.</p>
      <p className="muted small">Sahay stores the extracted text as a draft. Review it before adding anything to your health record.
        Photo reading may use an AI service. Use sample documents in this demo.</p>
      <label className="btn file-pick">
        <input className="sr-only" aria-label="Upload prescription or lab report" type="file" accept="application/pdf,image/jpeg,image/png,image/webp,application/json,application/fhir+json,.json" disabled={busy} onChange={(e) => upload(e.target)} />
        {busy ? "Reading…" : "Choose a file"}
      </label>
      {err && <div className="err" role="alert">{err}</div>}
      {draft && (
        <div className="notice">
          <p><b>{draft.filename}</b> · {saved ? "confirmed" : "draft"}</p>
          {!rows && <pre className="small upload-text">{draft.text}</pre>}
          {rows && !saved && (
            <>
              <p className="small">Check every row against your document. Empty means it could not be read.</p>
              {rows.medicines.map((m, i) => (
                <div key={i} className="row upload-row">
                  {field(`Medicine ${i + 1}`, m.name, (v) => med(i, { name: v }))}
                  {field(`Strength ${i + 1}`, m.strength, (v) => med(i, { strength: v || null }))}
                  {field(`How to take ${i + 1}`, m.frequency, (v) => med(i, { frequency: v || null }))}
                </div>
              ))}
              {rows.results.map((r, i) => (
                <div key={i} className="row upload-row">
                  {field(`Test ${i + 1}`, r.test, (v) => lab(i, { test: v }))}
                  {field(`Value ${i + 1}`, r.value, (v) => lab(i, { value: num(v) }))}
                  {field(`Unit ${i + 1}`, r.unit, (v) => lab(i, { unit: v || null }))}
                  {field(`Range low ${i + 1}`, r.ref_low, (v) => lab(i, { ref_low: num(v) }))}
                  {field(`Range high ${i + 1}`, r.ref_high, (v) => lab(i, { ref_high: num(v) }))}
                </div>
              ))}
            </>
          )}
          {!saved
            ? <button className="btn" aria-busy={busy} disabled={busy} onClick={save}>{rows ? "Save these rows to my record" : "Save this reviewed document"}</button>
            : <p role="status">Saved after your confirmation.
                {saved.medicines_saved ? ` ${saved.medicines_saved} medicine(s) added.` : ""}
                {saved.results_saved ? ` ${saved.results_saved} lab value(s) added.` : ""}
                {saved.results_not_charted?.length ? ` Not charted: ${saved.results_not_charted.join(", ")}.` : ""}</p>}
          {saved?.safety && (
            <ul className="flags" aria-label="Medicine check">
              {saved.safety.interactions?.map((i) => <li key={i.products.join()}><b>{i.severity} interaction</b> recorded: {i.products.join(" + ")}. {i.effect}.</li>)}
              {saved.safety.duplicates?.map((d) => <li key={d.molecule}><b>Same medicine twice:</b> {d.molecule} in {d.products.join(" and ")}.</li>)}
              {saved.safety.coverage_note && <li>{saved.safety.coverage_note}</li>}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
