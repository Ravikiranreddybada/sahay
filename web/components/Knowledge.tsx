"use client";
import { useEffect, useState } from "react";
import { Chevron, Refresh } from "./Icons";
import { DrillRow } from "./ui/DrillRow";
import { Fields } from "./ui/Fields";
import { Skeleton } from "./ui/Skeleton";
import { getJSON, postJSON } from "@/lib/api";
import { readableDate } from "@/lib/format";

type Doc = { doc_id: string; title: string; version: string; review_by: string | null; stale: boolean; chunks: number; passages: { id: string; section: string; text: string }[] };
type KB = { kb_version: string; embedder: string; files: string[]; indexed_docs: Doc[]; scheduled?: string[] };
type Ticket = { ticket_id: string; user_id: string; priority: string; reason: string; status: string; created_at: number; packet: Record<string, unknown> };

export function Knowledge({ readOnly = false }: { readOnly?: boolean }) {
  const [kb, setKb] = useState<KB | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => {
    getJSON<KB>("v1/kb").then(setKb).catch((e) => setErr(String(e.message)));
    getJSON<Ticket[]>("v1/handoffs").then(setTickets).catch((e) => setErr(String(e.message)));
  };
  useEffect(load, []);
  const reindex = async () => {
    setBusy(true);
    try {
      const r = await postJSON<{ chunks: number; re_embedded: number; kb_version: string }>("v1/kb/reindex", {});
      setMsg(`Re-indexed: ${r.chunks} chunks, ${r.re_embedded} re-embedded (content-hash diff), kb_version ${r.kb_version}.`);
      load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  async function reply(id: string, form: HTMLFormElement) {
    const message = String(new FormData(form).get("message") ?? "").trim();
    if (!message) return;
    setErr(null);
    try {
      await postJSON(`v1/handoffs/${id}/reply`, { message });
      form.reset();
      setMsg(`Reply sent on ${id}. The member sees it under Care requests.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }
  const resolve = async (id: string) => {
    setErr(null);
    try {
      await postJSON(`v1/handoffs/${id}/resolve`, { note: "resolved from ops console" });
      setMsg(`${id} is resolved.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
    load();
  };
  const open = tickets.filter((t) => t.status === "open").length;
  return (
    <div className="page office">
      <div className="page-head">
        <h2>Knowledge &amp; handoffs</h2>
        <p className="sub">Only the latest version of each SOP is indexed. Docs past their review date are served with a warning, never silently.</p>
      </div>
      {msg && <p className="notice" role="status">{msg}</p>}
      {err && <div className="err" role="alert">{err}</div>}
      {!kb && !err && <Skeleton label="Loading the knowledge base" lines={9} />}
      {kb && (
        <section className="sheet flush" aria-label="Knowledge base" tabIndex={0}>
          <div className="sheet-head padded">
            <h3 className="label">Knowledge base</h3>
            <span className="mono muted">kb {kb.kb_version.slice(0, 12)} · {kb.embedder} · {kb.files.length} files → {kb.indexed_docs.length} indexed</span>
            <span className="spacer" />
            {!readOnly && <button className="btn ghost" onClick={reindex} aria-busy={busy} disabled={busy}><Refresh size={16} />{busy ? "Re-indexing…" : "Re-index"}</button>}
          </div>
          <table className="table dense">
            <thead><tr><th>Document</th><th>Version</th><th>Review by</th><th>Status</th><th className="num">Passages</th></tr></thead>
            <tbody>
              {kb.indexed_docs.map((d) => (
                <DrillRow key={d.doc_id} span={5} name={<b>{d.title}</b>} sub={<span className="mono">{d.doc_id}</span>} cells={<>
                  <td className="mono">v{d.version}</td>
                  <td className="nowrap">{d.review_by ? readableDate(d.review_by) : "Not set"}</td>
                  <td>{d.stale ? <span className="badge badge-warn">stale</span> : <span className="badge">fresh</span>}</td>
                  <td className="num mono">{d.chunks}</td>
                </>}>
                  <div className="passages">{d.passages.map((p) => (
                    <details key={p.id}><summary><Chevron size={15} />{p.section}</summary><p className="drill-text">{p.text}</p></details>
                  ))}</div>
                </DrillRow>
              ))}
            </tbody>
          </table>
          <p className="fineprint padded">Files on disk: <span className="mono">{kb.files.join(", ")}</span>. Superseded versions (e.g. refund_policy_v1) are never indexed.
            {!!kb.scheduled?.length && <> Scheduled, not yet in force: <span className="mono">{kb.scheduled.join(", ")}</span>.</>}</p>
        </section>
      )}
      <section className="sheet flush" aria-label="Handoff queue" tabIndex={0}>
        <div className="sheet-head padded"><h3 className="label">Handoff queue</h3><span className="muted small">{open} open</span></div>
        <table className="table dense">
          <thead><tr><th>Ticket</th><th>Priority</th><th>Reason</th><th>Member</th><th>Status</th></tr></thead>
          <tbody>
            {tickets.map((t) => (
              <DrillRow key={t.ticket_id} span={5} name={<span className="mono">{t.ticket_id}</span>} cells={<>
                <td>{t.priority === "P1" ? <b className="bad-text">P1</b> : t.priority}</td>
                <td>{t.reason.replace(/_/g, " ")}</td>
                <td className="mono">{t.user_id}</td>
                <td>{t.status === "open" && !readOnly ? (
                  <form className="row" onSubmit={(e) => { e.preventDefault(); reply(t.ticket_id, e.currentTarget); }}>
                    <input className="cell-input" name="message" aria-label={`Reply to ${t.ticket_id}`} placeholder="Reply to the member" maxLength={1000} required />
                    <button className="btn">Send reply</button>
                    <button type="button" className="btn ghost" onClick={() => resolve(t.ticket_id)}>Resolve</button>
                  </form>
                ) : <span className="badge badge-ink">{t.status}</span>}</td>
              </>}>
                <h4 className="label">What the assistant hands over</h4>
                <Fields data={t.packet} />
              </DrillRow>
            ))}
            {!tickets.length && <tr><td colSpan={5} className="empty">No handoffs yet. An emergency or a request for a person makes one.</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  );
}
