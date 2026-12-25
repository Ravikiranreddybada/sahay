"use client";
import { WORKSPACE } from "@/lib/api";
import { useLoad } from "@/components/console/useLoad";
import c from "@/components/console/console.module.css";

type Amount = { turns: number; calls: number; tokens_in: number; tokens_out: number; cost_usd: number };
type Usage = { days: ({ day: string } & Amount)[]; period_days: number; total: Amount; limits: { turns_per_min: number; max_inflight: number; daily_tokens: number; daily_cost_usd: number } };
const n = (x: number) => x.toLocaleString("en-IN");
const usd = (x: number) => `$${x.toFixed(x < 1 ? 4 : 2)}`;

export function UsagePage() {
  const { data, error } = useLoad<Usage>("v1/org/usage", WORKSPACE);
  if (error) return <p className={c.error} role="alert">{error}</p>;
  if (!data) return <p className={c.muted} role="status">Reading the numbers…</p>;
  const { total, limits } = data;
  return (
    <div className={c.dash}>
      <dl className={c.stats}>
        <div><dt>Messages</dt><dd>{n(total.turns)}</dd><dd>in {data.period_days} days</dd></div>
        <div><dt>Model calls</dt><dd>{n(total.calls)}</dd><dd>with your own key</dd></div>
        <div><dt>Tokens</dt><dd>{n(total.tokens_in + total.tokens_out)}</dd><dd>{n(total.tokens_in)} in, {n(total.tokens_out)} out</dd></div>
        <div><dt>Cost, estimated</dt><dd>{usd(total.cost_usd)}</dd><dd>your provider&apos;s bill decides</dd></div>
      </dl>
      <h2 className={c.sub}>Your limits</h2>
      <p>{n(limits.turns_per_min)} messages each minute, {n(limits.max_inflight)} at the same time, {n(limits.daily_tokens)} tokens and {usd(limits.daily_cost_usd)} each day.</p>
      <p className={c.muted}>Above a limit the assistant asks people to wait. Emergency answers have no limit.</p>
      {!data.days.length ? <p className={c.empty}>No messages yet.</p> : (
        <div className={c.scroll} tabIndex={0} role="region" aria-label="Usage each day">
          <table className={c.table}><thead><tr><th scope="col">Day</th><th scope="col">Messages</th><th scope="col">Model calls</th><th scope="col">Tokens</th><th scope="col">Cost</th></tr></thead>
            <tbody>{data.days.map((d) => <tr key={d.day}><th scope="row">{d.day}</th><td>{n(d.turns)}</td><td>{n(d.calls)}</td><td>{n(d.tokens_in + d.tokens_out)}</td><td>{usd(d.cost_usd)}</td></tr>)}</tbody></table>
        </div>
      )}
    </div>
  );
}
