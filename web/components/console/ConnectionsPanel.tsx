"use client";
import { inOrg } from "@/lib/api";
import type { Org } from "@/lib/orgs";
import { useLoad } from "./useLoad";
import c from "./console.module.css";
import s from "./connections.module.css";

export type Option = { id: string; name: string; what: string; sign_in: "api_key" | "signed_token" | "approval"; state: "ready" | "blocked"; note: string; key_optional: boolean };
export type Group = { id: string; title: string; what: string; demo: string; options: Option[] };
export const SIGN_IN = { api_key: "API key", signed_token: "Signed token", approval: "Approval first" };

/** What the demo runs on, and what a client can connect. The demo has no login, so it has no key field. */
export function ConnectionsPanel({ org }: { org: Org }) {
  const { data, error } = useLoad<{ mode: "demo" | "live"; engine: string; groups: Group[] }>("v1/org/connections", inOrg("ops", org.id));
  if (error) return <p className={c.error} role="alert">{error}</p>;
  if (!data) return <p className={c.muted} role="status">Reading the connections…</p>;
  return (
    <>
      <p className={c.sample}><strong>No key is needed here.</strong> The demo runs on defaults. It has no login, so it never asks for a key. Do not send us one.</p>
      {data.groups.map((g) => (
        <section key={g.id} className={s.group} aria-labelledby={`group-${g.id}`}>
          <div className={s.head}><div><h2 id={`group-${g.id}`}>{g.title}</h2><p>{g.what}</p></div>
            <p className={s.now} data-on={g.id !== "network"}><b>{g.id === "network" ? "Off" : "On, demo data"}</b>{g.id === "ai" ? `${g.demo} (${data.engine})` : g.demo}</p></div>
          <h3>A client can connect</h3>
          <ul>{g.options.map((o) => (
            <li key={o.id}><div><b>{o.name}</b><p>{o.what} {o.note}</p></div>
              <span>{o.state === "blocked" ? "Not available yet" : `${SIGN_IN[o.sign_in]}${o.key_optional ? ", optional" : ""}`}</span></li>))}</ul>
        </section>
      ))}
    </>
  );
}
