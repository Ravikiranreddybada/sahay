"use client";
import { useCallback, useEffect, useState } from "react";
import { getJSON, postJSON } from "@/lib/api";

type Row = { trace_id: string; message: string; intent: string | null; answer: string; comment: string; tools: string[] };
type Draft = { message: string; intent: string; must_contain: string; must_not_contain: string; persona: string };

const draftOf = (r: Row): Draft => ({ message: r.message, intent: r.intent ?? "", must_contain: "", must_not_contain: "", persona: "U1001" });
const words = (s: string) => s.split(",").map((w) => w.trim()).filter(Boolean);

/** Thumbs-down turns. Approving one turns it into an eval case; it enters the gate once pulled and committed. */
export function FeedbackReview({ readOnly }: { readOnly: boolean }) {
  const [rows, setRows] = useState<Row[]>([]);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(() => getJSON<Row[]>("v1/feedback/review").then(setRows).catch((e) => setErr(String(e.message))), []);
  useEffect(() => { load(); }, [load]);

  const decide = async (r: Row, decision: "approved" | "rejected") => {
    const d = drafts[r.trace_id] ?? draftOf(r);
    setErr(null); setMsg(null);
    try {
      await postJSON(`v1/feedback/review/${r.trace_id}`, { ...d, decision, must_contain: words(d.must_contain), must_not_contain: words(d.must_not_contain) });
      setMsg(decision === "approved" ? "Saved as an eval case." : "Dismissed.");
      load();
    } catch (e) { setErr(String((e as Error).message)); }
  };

  return (
    <section className="sheet" aria-label="Thumbs-down review">
      <h3 className="section-head">Thumbs-down review</h3>
      <p className="muted">Say what the right behaviour is. Remove any names before approving; phone numbers and ids are redacted for you.</p>
      {msg && <p className="notice" role="status">{msg}</p>}
      {err && <div className="err" role="alert">{err}</div>}
      {!rows.length && <p className="muted">Nothing to review.</p>}
      {rows.map((r, i) => {
        const d = drafts[r.trace_id] ?? draftOf(r);
        const set = (patch: Partial<Draft>) => setDrafts((all) => ({ ...all, [r.trace_id]: { ...d, ...patch } }));
        const n = i + 1;
        return (
          <article key={r.trace_id} className="review">
            <p><strong>{r.message}</strong></p>
            <p className="muted">{r.answer || "No answer was recorded."}</p>
            <p className="mono muted">{r.intent} · tools: {r.tools.join(", ") || "none"}{r.comment && ` · “${r.comment}”`}</p>
            {!readOnly && (
              <>
                <div className="upload-row">
                  <input className="cell-input" aria-label={`Message ${n}`} value={d.message} onChange={(e) => set({ message: e.target.value })} />
                  <input className="cell-input" aria-label={`Expected intent ${n}`} placeholder="expected intent" value={d.intent} onChange={(e) => set({ intent: e.target.value })} />
                  <select className="cell-input" aria-label={`Run as ${n}`} value={d.persona} onChange={(e) => set({ persona: e.target.value })}>
                    <option value="U1001">U1001</option><option value="U1002">U1002</option><option value="U1003">U1003</option>
                  </select>
                </div>
                <div className="upload-row">
                  <input className="cell-input" aria-label={`Answer must contain ${n}`} placeholder="answer must contain (commas)" value={d.must_contain} onChange={(e) => set({ must_contain: e.target.value })} />
                  <input className="cell-input" aria-label={`Answer must not contain ${n}`} placeholder="must not contain (commas)" value={d.must_not_contain} onChange={(e) => set({ must_not_contain: e.target.value })} />
                </div>
                <div className="row">
                  <button className="btn primary" onClick={() => decide(r, "approved")}>Approve as eval case</button>
                  <button className="btn ghost" onClick={() => decide(r, "rejected")}>Dismiss</button>
                </div>
              </>
            )}
          </article>
        );
      })}
    </section>
  );
}
