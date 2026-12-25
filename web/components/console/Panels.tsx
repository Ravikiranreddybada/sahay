"use client";
import { useState } from "react";
import { Chevron } from "@/components/Icons";
import { getJSON } from "@/lib/api";
import { ACCENTS, demoLink, type Org } from "@/lib/orgs";
import { consoleAs, when } from "@/lib/workspace";
import { useLoad } from "./useLoad";
import s from "./console.module.css";

export type Save = (changes: { accent?: string; greeting?: string; agents?: string[] }) => Promise<boolean>;
type Panel = { org: Org; busy: boolean; save: Save };
const MAX_GREETING = 160;

export function Brand({ org, busy, save }: Panel) {
  const [accent, setAccent] = useState(org.accent);
  const [greeting, setGreeting] = useState(org.greeting);
  const changed = accent !== org.accent || greeting.trim() !== org.greeting;
  return (
    <div className={s.brand}>
      <form onSubmit={(e) => { e.preventDefault(); void save({ accent, greeting }); }}>
        <fieldset><legend>Colour</legend>
          <div className={s.swatches}>
            {Object.entries(ACCENTS).map(([name, hex]) => (
              <label key={name} style={{ "--own": hex } as React.CSSProperties}>
                <input type="radio" name="accent" value={name} checked={accent === name} onChange={() => setAccent(name)} /><i aria-hidden />{name}
              </label>
            ))}
          </div>
        </fieldset>
        <label className={s.field}>Greeting
          <textarea rows={3} value={greeting} minLength={3} maxLength={MAX_GREETING} required onChange={(e) => setGreeting(e.target.value)} />
          <span>{greeting.length} of {MAX_GREETING}. People see this first. It does not go to the model.</span>
        </label>
        <button type="submit" className={s.primary} aria-busy={busy} disabled={busy || !changed || greeting.trim().length < 3}>{busy ? "Saving…" : "Save the brand"}</button>
      </form>
      <figure className={s.preview} style={{ "--org": ACCENTS[accent] } as React.CSSProperties}>
        <figcaption>Preview</figcaption>
        <div><div className={s.previewHead}><b>{org.name}</b><span>AI assistant{org.live ? "" : " · demo"}</span></div>
          <p>{greeting || "…"}</p><p className={s.previewMe}>{org.prompts[0]}</p></div>
      </figure>
    </div>
  );
}

export function Agents({ org, busy, save }: Panel) {
  const toggle = (id: string) => void save({ agents: org.agents.filter((a) => !a.locked && a.enabled !== (a.id === id)).map((a) => a.id) });
  return (
    <ul className={s.agents}>
      {org.agents.map((a) => (
        <li key={a.id}>
          <div><h3>{a.name}</h3><p>{a.summary}</p></div>
          {a.locked ? <span className={s.locked}>Always on</span> : (
            <button type="button" role="switch" aria-checked={a.enabled} aria-label={a.name} disabled={busy} onClick={() => toggle(a.id)}><i aria-hidden />{a.enabled ? "On" : "Off"}</button>
          )}
        </li>
      ))}
    </ul>
  );
}

type Doc = { doc_id: string; title: string; version: string; stale: boolean; shared: boolean; sections: { id: string; heading: string; text: string }[] };
type Hit = { id: string; title: string; heading: string; text: string; keyword_rank: number | null; vector_rank: number | null };

export function KnowledgePanel({ org }: { org: Org }) {
  const { data, error } = useLoad<{ documents: Doc[]; chunks: number }>("v1/org/knowledge", consoleAs(org));
  return (
    <>
      <QuestionTest org={org} />
      <h2 className={s.sub}>Documents</h2>
      {error && <p className={s.error} role="alert">{error}</p>}
      {data ? (
        <><p className={s.muted}>{data.documents.length} documents, {data.chunks} passages. A client adds its own documents.</p>
          <ul className={s.docs}>{data.documents.map((d) => (
            <li key={d.doc_id}><details>
              <summary><Chevron size={16} /><span><b>{d.title}</b><span>{d.doc_id.startsWith("medlineplus_") ? "MedlinePlus" : "Written for this demo"} · {d.sections.length} passages{d.stale ? " · needs review" : ""}</span></span></summary>
              {d.sections.map((x) => <div key={x.id}><h3>{x.heading}</h3><p>{x.text}</p></div>)}
            </details></li>
          ))}</ul></>
      ) : !error && <p className={s.muted} role="status">Reading the documents…</p>}
    </>
  );
}

/** Shows which passage a question finds, before a patient asks it. */
export function QuestionTest({ org }: { org: Org }) {
  const as = consoleAs(org);
  const [q, setQ] = useState("");
  const [found, setFound] = useState<{ hits: Hit[] } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function search() {
    setBusy(true);
    setProblem(null);
    try {
      setFound(await getJSON<{ hits: Hit[] }>(`v1/org/knowledge/search?q=${encodeURIComponent(q.trim())}`, as));
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <form className={s.search} onSubmit={(e) => { e.preventDefault(); void search(); }}>
        <label className={s.field}>Test a question
          <input value={q} minLength={2} maxLength={200} required placeholder="For example: opening hours" onChange={(e) => setQ(e.target.value)} /></label>
        <button type="submit" className={s.primary} aria-busy={busy} disabled={busy || q.trim().length < 2}>{busy ? "Searching…" : "Search"}</button>
      </form>
      {problem && <p className={s.error} role="alert">{problem}</p>}
      <div role="status">
        {found && (found.hits.length ? (
          <ol className={s.hits}>{found.hits.map((h) => (
            <li key={h.id}><h3>{h.title}</h3><p>{h.text}</p>
              <p className={s.muted}>Keyword rank {h.keyword_rank ?? "none"} · meaning rank {h.vector_rank ?? "none"}</p></li>))}</ol>
        ) : <p className={s.empty}>No passage found. The assistant would say that it does not know.</p>)}
      </div>
    </>
  );
}

type Queue = { refills: { request_id: string; medicine: string; status: string; created_at: number | string }[]; care_requests: { ticket_id: string; priority: string; reason: string; status: string; created_at: number | string }[] };

export function Requests({ org }: { org: Org }) {
  const { data, error, busy, reload } = useLoad<Queue>("v1/org/queue", consoleAs(org));
  const [kind, setKind] = useState("All");
  const all = data ? [
    ...data.refills.map((r) => ({ id: r.request_id, kind: "Refill", what: r.medicine, status: r.status, at: r.created_at })),
    ...data.care_requests.map((t) => ({ id: t.ticket_id, kind: "Care request", what: `${t.reason} (${t.priority})`, status: t.status, at: t.created_at })),
  ] : [];
  const rows = kind === "All" ? all : all.filter((r) => r.kind === kind);
  return (
    <>
      <div className={s.filters}>
        <div role="group" aria-label="Type of request">{["All", "Refill", "Care request"].map((k) => (
          <button key={k} type="button" aria-pressed={kind === k} onClick={() => setKind(k)}>{k} {all.filter((r) => k === "All" || r.kind === k).length}</button>))}</div>
        <button type="button" className={s.quiet} onClick={reload} disabled={busy}>Refresh</button>
      </div>
      {error && <p className={s.error} role="alert">{error}</p>}
      {!data && !error && <p className={s.muted} role="status">Reading the requests…</p>}
      {!!all.length && !rows.length && <p className={s.empty}>No requests of this type.</p>}
      {data && !all.length && <p className={s.empty}>No requests yet. <a href={demoLink(org.id, "I want to talk to a person")}>Ask the assistant for a person</a>, then refresh.</p>}
      {!!rows.length && (
        <div className={s.scroll} tabIndex={0} role="region" aria-label="Requests">
          <table className={s.table}><thead><tr><th scope="col">Request</th><th scope="col">Type</th><th scope="col">Details</th><th scope="col">Status</th><th scope="col">Time</th></tr></thead>
            <tbody>{rows.map((r) => <tr key={r.id}><th scope="row">{r.id}</th><td>{r.kind}</td><td>{r.what.replaceAll("_", " ")}</td><td>{r.status.replaceAll("_", " ")}</td><td>{when(r.at)}</td></tr>)}</tbody></table>
        </div>
      )}
      <p className={s.muted}>Nobody staffs this demo, so requests stay open.</p>
    </>
  );
}
