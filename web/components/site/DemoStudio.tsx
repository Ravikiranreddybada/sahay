"use client";
import Link from "next/link";
import { useState } from "react";
import { Assistant } from "@/components/assistant/Assistant";
import type { Turn } from "@/components/assistant/useAssistant";
import { Check, Chevron, Panel } from "@/components/Icons";
import { sourceName } from "@/lib/answer";
import { KIND_LABEL, ORGS, orgById, type Org } from "@/lib/orgs";
import { useOrg } from "@/lib/useOrg";
import { walkFor } from "@/lib/walk";
import s from "./demo.module.css";

const NODE_NAMES: Record<string, string> = {
  guard_in: "Checked for private data and emergencies", emergency: "Used the fixed emergency guidance", classify: "Understood the question",
  smalltalk: "Replied to a greeting", handoff: "Recorded a care request", plan_tools: "Chose which records to read", confirm: "Handled your confirmation",
  retrieve: "Searched the documents", answer: "Wrote the answer", verify: "Checked the answer with its sources", finalize: "Saved the trace",
};
const EMPTY: Turn = { steps: [], result: null };

/** The live demo: choose an organisation, talk to it, and see what the engine did. */
export function DemoStudio({ orgId, question }: { orgId?: string; question?: string }) {
  const [id, setId] = useState(orgById(orgId).id);
  const [first, setFirst] = useState(question);
  const [turn, setTurn] = useState<Turn>(EMPTY);
  const [steps, setSteps] = useState(true);
  const org = useOrg(id);
  const choose = (next: string) => { setId(next); setFirst(undefined); setTurn(EMPTY); };
  return (
    <div className={s.studio} data-steps={steps || undefined} style={{ "--org": org.accent_hex } as React.CSSProperties}>
      <div className={s.side}>
        <header>
          <h1>Talk to Sahay</h1>
          <p>This is the real assistant with synthetic records. You do not need a login.</p>
        </header>
        <fieldset className={s.picker}>
          <legend>Choose an organisation</legend>
          {ORGS.map((o) => (
            <label key={o.id} style={{ "--own": (o.id === id ? org : o).accent_hex } as React.CSSProperties}>
              <input type="radio" name="org" value={o.id} checked={o.id === id} onChange={() => choose(o.id)} />
              <i aria-hidden>{o.name.charAt(0)}</i>
              <span><b>{o.name}</b> <small>{KIND_LABEL[o.kind]}</small></span>
              <Check size={18} />
            </label>
          ))}
        </fieldset>
        <div className={s.more}>
          <Link href={walkFor(id)[0].href}>Show me around</Link>
          <Link href={`/console?org=${id}`}>Admin console</Link>
        </div>
      </div>
      <div className={s.chat}>
        <Assistant key={id} org={org} firstMessage={first} onTurn={setTurn} action={
          <button type="button" className={s.stepsBtn} aria-expanded={steps} aria-controls="trace-panel" onClick={() => setSteps(!steps)}><Panel size={18} /> Steps</button>
        } />
      </div>
      <Trace turn={turn} org={org} />
    </div>
  );
}

function Trace({ turn, org }: { turn: Turn; org: Org }) {
  const { steps, result } = turn;
  const agents = org.agents.filter((a) => a.enabled);
  const tools = [...new Set(result?.tools?.map((t) => t.tool) ?? [])];
  return (
    <aside id="trace-panel" className={s.trace} aria-labelledby="trace">
      <h2 id="trace">What the engine did</h2>
      {!steps.length && !result && <p>Ask a question. The steps appear here while it works.</p>}
      {!!steps.length && <ol>{steps.map((n, i) => <li key={i}><span aria-hidden><Check size={13} /></span> {NODE_NAMES[n] ?? n.replaceAll("_", " ")}</li>)}</ol>}
      {result && (
        <dl>
          <div><dt>Tools used</dt><dd>{tools.length ? tools.map((t) => <code key={t}>{t}</code>) : "None"}</dd></div>
          <div><dt>Sources</dt><dd>{result.citations.length ? [...new Set(result.citations.map(sourceName))].join(", ") : "None"}</dd></div>
          <div><dt>Time</dt><dd>{(result.totals.latency_ms / 1000).toFixed(1)} s</dd></div>
          {!!result.totals.before_ms && <div><dt>Wait before it</dt><dd>{(result.totals.before_ms / 1000).toFixed(1)} s</dd></div>}
          <div><dt>Model calls</dt><dd>{result.totals.llm_calls}</dd></div>
          <div><dt>Engine</dt><dd>{result.degraded ? "The AI model was busy. The offline engine did a part." : result.mode}</dd></div>
        </dl>
      )}
      {result?.trace_id && !org.live && (
        <p><a href={`/app?view=traces&trace=${encodeURIComponent(result.trace_id)}`} target="_blank" rel="noopener">Open the trace</a></p>
      )}
      <details>
        <summary>{agents.length} agents switched on <Chevron size={18} /></summary>
        <ul>{agents.map((a) => <li key={a.id}>{a.name}</li>)}</ul>
      </details>
    </aside>
  );
}
