"use client";
import { useEffect, useMemo, useState } from "react";
import { Alert, ChatIcon, Search } from "./Icons";
import { Waterfall } from "./Waterfall";
import { FeedbackReview } from "./FeedbackReview";
import { Skeleton } from "./ui/Skeleton";
import { getJSON, type Trace, type TraceRow } from "@/lib/api";
import { readParam } from "@/lib/urlState";

const topic = (intent: string | null) => (intent ?? "none").replace(/_/g, " ");

export function Traces({ readOnly = false, onAsk }: { readOnly?: boolean; onAsk?: () => void }) {
  const [rows, setRows] = useState<TraceRow[] | null>(null);
  const [find, setFind] = useState("");
  const [intent, setIntent] = useState("");
  const [ungrounded, setUngrounded] = useState(false);
  const intents = useMemo(() => [...new Set((rows ?? []).map((r) => topic(r.intent)))].sort(), [rows]);
  const needle = find.trim().toLowerCase();
  const shown = (rows ?? []).filter((r) => (!needle || `${r.query} ${r.user_id} ${r.trace_id}`.toLowerCase().includes(needle))
    && (!intent || topic(r.intent) === intent) && (!ungrounded || !r.grounded));
  const [sel, setSel] = useState<Trace | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { getJSON<TraceRow[]>("v1/traces?limit=100").then(setRows).catch((e) => { setErr(String(e.message)); setRows([]); }); }, []);
  const open = (id: string) => getJSON<Trace>(`v1/traces/${id}`).then(setSel).catch((e) => setErr(String(e.message)));
  useEffect(() => { // "Open the trace" on the demo page names one trace in the address
    const wanted = readParam("trace");
    if (wanted) getJSON<Trace>(`v1/traces/${encodeURIComponent(wanted)}`).then(setSel).catch((e) => setErr(String(e.message)));
  }, []);
  return (
    <div className="page office">
      <div className="page-head">
        <h2>Traces</h2>
        <p className="sub">Every turn is a trace; every node, LLM call, tool call and retrieval is a span. Start debugging here, not in the prompt.</p>
      </div>
      {err && <div className="err" role="alert">{err}</div>}
      <FeedbackReview readOnly={readOnly} />
      <div className="toolbar" role="search" aria-label="Filter traces">
        <label className="field-find"><Search size={17} /><span className="sr-only">Find a trace</span>
          <input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Find by question, person or trace id" /></label>
        <select className="select" aria-label="Intent" value={intent} onChange={(e) => setIntent(e.target.value)}>
          <option value="">All intents</option>{intents.map((x) => <option key={x} value={x}>{x}</option>)}
        </select>
        <button type="button" className="chip" aria-pressed={ungrounded} onClick={() => setUngrounded(!ungrounded)}><Alert size={14} />Not grounded only</button>
        <span className="muted small" aria-live="polite">{rows ? `${shown.length} of ${rows.length}` : ""}</span>
      </div>
      <div className="split wide">
        <section className="sheet flush">
          <table className="table dense">
            <thead><tr><th>Query</th><th>Intent</th><th className="num">ms</th></tr></thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.trace_id} className="click" aria-selected={sel?.trace_id === r.trace_id} tabIndex={0}
                  onClick={() => open(r.trace_id)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(r.trace_id); } }}>
                  <td>{r.query}<span className="cell-sub mono">{r.user_id} · {new Date(r.started_at * 1000).toLocaleTimeString("en-IN")}</span></td>
                  <td>{topic(r.intent)}{!r.grounded && <span className="warn"> <Alert size={14} title="Not grounded" /></span>}</td>
                  <td className="num mono">{r.latency_ms.toFixed(0)}</td>
                </tr>
              ))}
              {!rows && <tr><td colSpan={3}><Skeleton label="Loading traces" /></td></tr>}
              {rows && !shown.length && <tr><td colSpan={3} className="empty">
                <p>{rows.length ? "No trace matches these filters." : "No traces yet. A question in the chat makes the first one."}</p>
                {rows.length ? <button type="button" className="btn" onClick={() => { setFind(""); setIntent(""); setUngrounded(false); }}>Clear filters</button>
                  : onAsk && <button type="button" className="btn primary" onClick={onAsk}><ChatIcon size={16} />Open the chat</button>}
              </td></tr>}
            </tbody>
          </table>
        </section>
        <section className="sheet">
          {sel ? (
            <>
              <h3 className="trace-title">{sel.query}</h3>
              <dl className="totals">
                <div><dt>Trace</dt><dd className="mono">{sel.trace_id.slice(0, 12)}</dd></div>
                <div><dt>Latency</dt><dd className="mono">{sel.totals.latency_ms.toFixed(1)} ms</dd></div>
                <div><dt>Wait before</dt><dd className="mono">{(sel.totals.before_ms ?? 0).toFixed(1)} ms</dd></div>
                <div><dt>LLM calls</dt><dd className="mono">{sel.totals.llm_calls}</dd></div>
                <div><dt>Tool calls</dt><dd className="mono">{sel.totals.tool_calls}</dd></div>
                <div><dt>Tokens</dt><dd className="mono">{sel.totals.tokens_in} / {sel.totals.tokens_out}</dd></div>
                <div><dt>Cost</dt><dd className="mono">${sel.totals.cost_usd.toFixed(5)}</dd></div>
              </dl>
              <Waterfall trace={sel} />
            </>
          ) : <p className="muted">Select a trace. Click any span to see its attributes: retrieved chunk ranks, tool args, verifier problems, tokens.</p>}
        </section>
      </div>
    </div>
  );
}
