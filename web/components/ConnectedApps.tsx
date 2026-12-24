"use client";
import { useCallback, useEffect, useState } from "react";
import { delJSON, getJSON } from "@/lib/api";

type Connection = { id: string; client: string; access: string[]; last_used_at: number; expires_at: number };
type Connections = { url: string | null; connections: Connection[] };

const day = (seconds: number) => new Date(seconds * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

/** Outside apps (over MCP) that may read this account, and the way to cut them off. */
export function ConnectedApps({ user }: { user: string }) {
  const [data, setData] = useState<Connections | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = useCallback(() => getJSON<Connections>("v1/me/connections", user).then(setData).catch((e) => setErr(String(e.message))), [user]);
  useEffect(() => { setData(null); setErr(null); load(); }, [load]);
  if (!data?.url) return err ? <div className="err" role="alert">{err}</div> : null;

  const remove = async (id: string) => {
    setErr(null);
    await delJSON(`v1/me/connections/${id}`, user).catch((e) => setErr(String(e.message)));
    load();
  };

  return (
    <section className="block" aria-label="Connected apps">
      <h3 className="section-head">Connected apps</h3>
      <p className="muted">Another assistant, such as Claude Desktop, can read your records here if you approve it. It cannot book, cancel or change anything.</p>
      <p className="muted">Address to add in that app: <code>{data.url}</code></p>
      {err && <div className="err" role="alert">{err}</div>}
      {!data.connections.length && <p className="muted">Nothing is connected.</p>}
      {data.connections.map((c) => (
        <div key={c.id} className="review">
          <p><strong>{c.client}</strong> · can read: {c.access.join(", ")}</p>
          <p className="muted">Active since {day(c.last_used_at)}, ends {day(c.expires_at)} unless used again.</p>
          <button className="btn ghost" onClick={() => remove(c.id)}>Remove access</button>
        </div>
      ))}
    </section>
  );
}
