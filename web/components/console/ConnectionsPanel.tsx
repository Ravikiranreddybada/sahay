"use client";
import type { Org } from "@/lib/orgs";
import { type Connections, consoleAs } from "@/lib/workspace";
import { useLoad } from "./useLoad";
import c from "./console.module.css";
import s from "./connections.module.css";

export const SIGN_IN = { api_key: "API key", signed_token: "Signed token", staff_sign_in: "Each person signs in", approval: "Approval first" };

const NOT_IN_DEMO = new Set(["network", "slack", "gmail", "calendar"]);

/** What the demo runs on, and what a client can connect. The demo has no login, so it has no key field. */
export function ConnectionsPanel({ org }: { org: Org }) {
  const { data, error } = useLoad<Connections>("v1/org/connections", consoleAs(org));
  if (error) return <p className={c.error} role="alert">{error}</p>;
  if (!data) return <p className={c.muted} role="status">Reading the connections…</p>;
  return (
    <>
      <p className={c.sample}><strong>No key is needed here.</strong> The demo runs on defaults. It has no login, so it never asks for a key. Do not send us one.</p>
      {data.groups.map((g) => (
        <section key={g.id} className={s.group} aria-labelledby={`group-${g.id}`}>
          <div className={s.head}><div><h2 id={`group-${g.id}`}>{g.title}</h2><p>{g.what}</p></div>
            <p className={s.now} data-on={!NOT_IN_DEMO.has(g.id)}><b>{NOT_IN_DEMO.has(g.id) ? "Off" : "On, demo data"}</b>{g.id === "ai" ? `${g.demo} (${data.engine})` : g.demo}</p></div>
          <h3>A client can connect</h3>
          <ul>{g.options.map((o) => (
            <li key={o.id}><div><b>{o.name}</b><p>{o.what} {o.note}</p></div>
              <span>{o.state === "blocked" ? "Not available yet" : `${SIGN_IN[o.sign_in]}${o.key_optional ? ", optional" : ""}`}</span></li>))}</ul>
        </section>
      ))}
    </>
  );
}
