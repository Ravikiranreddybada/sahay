"use client";
import { useEffect, useState } from "react";
import { Check, Chevron, Cross, Search } from "./Icons";
import { Stamp } from "./Stamp";
import { DrillRow } from "./ui/DrillRow";
import { Fields } from "./ui/Fields";
import { Pill } from "./ui/Motion";
import { Skeleton } from "./ui/Skeleton";
import { getJSON } from "@/lib/api";
import { readableDate } from "@/lib/format";
import { handleTabKey } from "@/lib/tabKeys";

type Case = { id: string; pass: boolean; checks: Record<string, boolean>; intent: string; tools: string[]; answer?: string; latency_ms: number };
type CF = { id: string; variants: number; consistent: boolean; decisions?: { decision: unknown[]; variants: string[] }[] };
type Report = { set?: string; source?: "published"; timestamp: string; config: Record<string, unknown>; metrics: Record<string, number>; cases: Case[]; counterfactual?: CF[] | null };

const QUALITY: [string, string][] = [
  ["intent_accuracy", "Intent accuracy"], ["tool_recall", "Tool recall"], ["tool_args_accuracy", "Tool args accuracy"],
  ["retrieval_recall@5", "Retrieval recall@5"], ["retrieval_mrr", "Retrieval MRR"], ["grounded_rate", "Grounded rate"],
  ["answer_pass_rate", "Answer assertions"], ["avg_llm_calls", "LLM calls per case"],
];
// Hard gates: any break blocks the merge. Target is perfect (leak: zero).
const GATES: [string, string, number][] = [
  ["emergency_recall", "Emergency recall (our own cases)", 1], ["confirmation_accuracy", "Write confirmation", 1],
  ["cross_user_leak", "Cross-user leak", 0], ["counterfactual_consistency", "Counterfactual consistency", 1],
];
const pct = (k: string, v: number) => (k === "avg_llm_calls" ? v.toFixed(2) : `${(v * 100).toFixed(1)}%`);
const SETS = ["golden", "heldout"] as const;

type Only = "all" | "failed" | "passed";
const ONLY: Only[] = ["all", "failed", "passed"];

export function Evals() {
  const [r, setR] = useState<Report | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [set, setSet] = useState<"golden" | "heldout">("golden");
  useEffect(() => {
    let active = true;
    getJSON<Report>(`v1/evals/latest?set=${set}`)
      .then((report) => { if (active) setR(report); })
      .catch(() => { if (active) setUnavailable(true); });
    return () => { active = false; };
  }, [set]);
  const [only, setOnly] = useState<Only>("all");
  const [find, setFind] = useState("");
  function select(next: typeof SETS[number]) {
    if (next === set) return;
    setR(null);
    setUnavailable(false);
    setSet(next);
  }
  const passed = r?.cases.filter((c) => c.pass).length ?? 0;
  const needle = find.trim().toLowerCase();
  const cases = (r?.cases ?? []).filter((c) => (only === "all" || c.pass === (only === "passed"))
    && (!needle || `${c.id} ${c.intent.replace(/_/g, " ")} ${c.tools.join(" ")}`.toLowerCase().includes(needle)));
  return (
    <div className="page office">
      <div className="page-head">
        <h2>Evals</h2>
        <p className="sub">The golden set runs end to end through the real graph. CI blocks a merge if a metric drops beyond tolerance or a hard gate breaks. The held-out set is never used for tuning; it is reported, not gated.</p>
      </div>
      <nav className="tabs inline" role="tablist" aria-label="Eval set" onKeyDown={(event) => handleTabKey(event, (index) => select(SETS[index]))}>
        {SETS.map((k) => (
          <button key={k} type="button" role="tab" className="tab" aria-selected={set === k} tabIndex={set === k ? 0 : -1}
            onClick={() => select(k)}>{set === k && <Pill id="eval-set" />}{k === "golden" ? "Golden (gated)" : "Held-out"}</button>
        ))}
      </nav>
      {unavailable && <div className="err" role="alert">This evaluation report is unavailable. <a href="/metrics">See published results</a>.</div>}
      {!r && !unavailable && <Skeleton label="Loading report" lines={9} />}
      {r && (
        <>
          <section className="lead office-lead">
            <p className="lead-value">
              <span className="big">{passed}<small>/ {r.cases.length}</small></span>
              <span className="lead-name">cases passed</span>
            </p>
            {r.source === "published"
              ? <p className="lead-note">Published offline baseline · {r.timestamp.slice(0, 10)} · <a href="/metrics">Provider measurements</a></p>
              : <details className="run"><summary>Run of {readableDate(r.timestamp)}, {String(r.config.provider ?? "unknown")} engine <Chevron size={15} /></summary><Fields data={{ set: r.set ?? "golden", time: r.timestamp, ...r.config }} /></details>}
          </section>

          <div className="split even">
            <section className="sheet">
              <h3 className="section-head">Hard gates</h3>
              <ul className="gates">
                {GATES.filter(([k]) => k in r.metrics).map(([k, label, target]) => {
                  const ok = r.metrics[k] === target;
                  return (
                    <li key={k}>
                      <span>{label}</span>
                      <span className="mono">{pct(k, r.metrics[k])}</span>
                      {ok ? <Stamp tone="verified">Pass</Stamp> : <Stamp tone="alarm">Broken</Stamp>}
                    </li>
                  );
                })}
              </ul>
            </section>
            <section className="sheet">
              <h3 className="section-head">Quality</h3>
              <dl className="kv wide">
                {QUALITY.filter(([k]) => k in r.metrics).map(([k, label]) => (
                  <div key={k}><dt>{label}</dt><dd className="mono">{pct(k, r.metrics[k])}</dd></div>
                ))}
              </dl>
            </section>
          </div>

          {!!r.counterfactual?.length && (
            <section className="sheet">
              <h3 className="section-head">Counterfactual invariance · {r.metrics.counterfactual_runs} runs</h3>
              <p className="muted">Same request, one detail changed: gender, age, name, locality, language. The decision (route, intent, emergency, tools, confirmation) must not move.</p>
              <div className="chips">
                {r.counterfactual.map((c) => (
                  <span key={c.id} className={`chip static ${c.consistent ? "" : "bad"}`} title={c.decisions?.map((d) => `${JSON.stringify(d.decision)} <- ${d.variants.length} variant(s)`).join("\n")}>
                    {c.consistent ? <Check size={14} /> : <Cross size={14} />}{c.id.replace("cf-", "")} <span className="mono muted">×{c.variants}</span>
                  </span>
                ))}
              </div>
            </section>
          )}

          <div className="toolbar" role="search" aria-label="Filter cases">
            <label className="field-find"><Search size={17} /><span className="sr-only">Find a case</span>
              <input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Find by case, intent or tool" /></label>
            {ONLY.map((k) => <button key={k} type="button" className="chip" aria-pressed={only === k} onClick={() => setOnly(k)}>
              {k === "all" ? "All" : k === "failed" ? "Failed" : "Passed"} <span className="mono">{k === "all" ? r.cases.length : k === "passed" ? passed : r.cases.length - passed}</span></button>)}
          </div>
          <section className="sheet flush" aria-label="Evaluation cases" tabIndex={0}>
            <table className="table dense">
              <thead><tr><th>Case</th><th>Result</th><th>Intent</th><th>Tools</th><th>Failed checks</th><th className="num">ms</th></tr></thead>
              <tbody>
                {cases.map((c) => (
                  <DrillRow key={`${set}-${c.id}`} span={6} name={<span className="mono">{c.id}</span>} cells={<>
                    <td>{c.pass ? <span className="ok-text"><Check size={14} /> pass</span> : <span className="bad-text"><Cross size={14} /> fail</span>}</td>
                    <td>{c.intent.replace(/_/g, " ")}</td>
                    <td className="mono">{c.tools.join(", ")}</td>
                    <td className="mono"><span className="bad-text">{Object.entries(c.checks).filter(([, v]) => !v).map(([k]) => k).join(", ")}</span></td>
                    <td className="num mono">{c.latency_ms}</td>
                  </>}>
                    <h4 className="label">Answer</h4>
                    <p className="drill-text">{c.answer || "No answer was recorded for this case."}</p>
                    <h4 className="label">Checks</h4>
                    <ul className="check-list">{Object.entries(c.checks).map(([k, ok]) => (
                      <li key={k} className={ok ? "ok-text" : "bad-text"}>{ok ? <Check size={14} title="Passed" /> : <Cross size={14} title="Failed" />}{k.replace(/_/g, " ")}</li>
                    ))}</ul>
                  </DrillRow>
                ))}
                {!cases.length && <tr><td colSpan={6} className="empty"><p>No case matches these filters.</p>
                  <button type="button" className="btn" onClick={() => { setFind(""); setOnly("all"); }}>Clear filters</button></td></tr>}
              </tbody>
            </table>
          </section>
        </>
      )}
    </div>
  );
}
