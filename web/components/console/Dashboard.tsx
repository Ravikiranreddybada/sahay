"use client";
import { useState } from "react";
import { inOrg, WORKSPACE } from "@/lib/api";
import { demoLink } from "@/lib/orgs";
import { sourceName } from "@/lib/answer";
import { useLoad } from "./useLoad";
import s from "./console.module.css";

type Bar = { label: string; value: number };
type Numbers = {
  source: "live" | "sample"; synthetic: boolean; days: number; turns: number; conversations: number; answered_pct: number | null; success_pct: number | null; grounded_pct: number | null;
  escalated: number; abstained: number; emergencies: number; p50_ms: number | null; p95_ms: number | null; cost_usd: number;
  by_day: { day: string; turns: number }[]; by_intent: { label: string; turns: number }[]; by_tool: { tool: string; calls: number }[]; outcomes: { label: string; turns: number }[];
};
const RANGES = [7, 14, 30];
const day = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" });
const pct = (n: number | null) => (n === null ? "–" : `${n}%`);
const secs = (ms: number | null) => (ms === null ? "–" : `${(ms / 1000).toFixed(1)} s`);

export function Dashboard({ org, start = "live", client = false }: { org: string; start?: "live" | "sample"; client?: boolean }) {
  const [source, setSource] = useState(start);
  const [days, setDays] = useState(7);
  const { data, error, busy, reload } = useLoad<Numbers>(`v1/org/analytics?days=${days}&source=${source}`, client ? WORKSPACE : inOrg("ops", org));
  const empty = data?.source === "live" && data.turns === 0;
  return (
    <div className={s.dash} aria-busy={busy}>
      <div className={s.filters}>
        {!client && <div role="group" aria-label="Which numbers">
          <button type="button" aria-pressed={source === "live"} onClick={() => setSource("live")}>Your chats</button>
          <button type="button" aria-pressed={source === "sample"} onClick={() => setSource("sample")}>Sample data</button>
        </div>}
        <label>Period <select value={days} onChange={(e) => setDays(Number(e.target.value))}>{RANGES.map((d) => <option key={d} value={d}>{d} days</option>)}</select></label>
        <button type="button" onClick={reload} disabled={busy}>Refresh</button>
      </div>
      {error && <p className={s.error} role="alert">{error}</p>}
      {!data && !error && <p className={s.muted} role="status">Reading the numbers…</p>}
      {data?.synthetic && <p className={s.sample}><strong>Sample data.</strong> These numbers are generated. They do not measure Sahay.</p>}
      {empty && client && <p className={s.empty}>No chats in this period.</p>}
      {empty && !client && <p className={s.empty}>No chats yet. <a href={demoLink(org)}>Ask this assistant something</a>, then refresh. Or open the sample data.</p>}
      {data && !empty && <Body data={data} />}
    </div>
  );
}

function Body({ data }: { data: Numbers }) {
  return (
    <>
      <dl className={s.stats}>
        <div><dt>Messages</dt><dd>{data.turns}</dd><dd>in {data.conversations} {data.conversations === 1 ? "chat" : "chats"}</dd></div>
        <div><dt>Answered and checked</dt><dd>{pct(data.success_pct)}</dd><dd>of all messages, {data.abstained} not known</dd></div>
        <div><dt>Checked against sources</dt><dd>{pct(data.grounded_pct)}</dd><dd>of real answers, refusals left out</dd></div>
        <div><dt>Typical time</dt><dd>{secs(data.p50_ms)}</dd><dd>slowest 5% from {secs(data.p95_ms)}</dd></div>
      </dl>
      <div className={s.charts}>
        <Days title="Messages each day" rows={data.by_day.map((d) => ({ label: day(d.day), value: d.turns }))} />
        <Bars title="What people ask about" unit="messages" rows={data.by_intent.map((x) => ({ label: x.label, value: x.turns }))} />
        <Bars title="How it ended" unit="messages" rows={data.outcomes.map((x) => ({ label: x.label, value: x.turns }))} />
        <Bars title="Records read" unit="calls" rows={data.by_tool.map((x) => ({ label: `${sourceName(`tool:${x.tool}`)} (${x.tool})`, value: x.calls }))} />
      </div>
      <p className={s.muted}>Emergencies: {data.emergencies}. Sent to a person: {data.escalated}. Model cost: ${data.cost_usd.toFixed(4)}{data.synthetic ? " (sample)" : ""}.</p>
    </>
  );
}

/** One series, so one colour and no legend. Hover or focus shows the value; the table holds them all. */
function Days({ title, rows }: { title: string; rows: Bar[] }) {
  const [at, setAt] = useState<number | null>(null);
  const top = Math.max(1, ...rows.map((r) => r.value));
  const shown = at === null ? null : rows[at];
  return (
    <figure className={s.wide}>
      <figcaption><h3>{title}</h3><span aria-hidden>{shown ? `${shown.label}: ${shown.value}` : `Highest: ${top}`}</span></figcaption>
      <div className={s.days} aria-hidden onPointerLeave={() => setAt(null)}>
        {rows.map((r, i) => <div key={r.label} data-at={at === i} onPointerEnter={() => setAt(i)}><i style={{ height: `${(100 * r.value) / top}%` }} /></div>)}
      </div>
      <div className={s.axis} aria-hidden><span>{rows[0]?.label}</span><span>{rows.at(-1)?.label}</span></div>
      <Table title={title} rows={rows} unit="messages" />
    </figure>
  );
}

export function Bars({ title, rows, unit }: { title: string; rows: Bar[]; unit: string }) {
  const top = Math.max(1, ...rows.map((r) => r.value));
  return (
    <figure>
      <figcaption><h3>{title}</h3></figcaption>
      {rows.length ? (
        <ul className={s.bars} aria-label={title}>
          {rows.map((r) => <li key={r.label} title={`${r.label}: ${r.value} ${unit}`}><span>{r.label}</span><b>{r.value}</b><i aria-hidden style={{ width: `${(100 * r.value) / top}%` }} /></li>)}
        </ul>
      ) : <p className={s.muted}>None in this period.</p>}
    </figure>
  );
}

function Table({ title, rows, unit }: { title: string; rows: Bar[]; unit: string }) {
  return (
    <details><summary>Show as a table</summary>
      <table className={s.table}><caption className="sr-only">{title}</caption><thead><tr><th scope="col">Day</th><th scope="col">{unit}</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.label}><th scope="row">{r.label}</th><td>{r.value}</td></tr>)}</tbody></table>
    </details>
  );
}
