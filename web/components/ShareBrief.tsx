"use client";
import { CopyButton } from "./ui/CopyButton";
import { useCallback, useEffect, useState } from "react";
import { delJSON, getJSON, postJSON } from "@/lib/api";

type Link = { id: string; member: string; expires_at: number; opened: number };

const when = (seconds: number) => new Date(seconds * 1000).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** A link to this person's visit brief for a doctor. Made only after "Yes"; shown once; removable. */
export function ShareBrief({ user, member }: { user: string; member: string }) {
  const [links, setLinks] = useState<Link[]>([]);
  const [days, setDays] = useState(1);
  const [asking, setAsking] = useState(false);
  const [url, setUrl] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(() => getJSON<{ links: Link[] }>("v1/me/briefs", user).then((r) => setLinks(r.links.filter((l) => l.member === member))), [user, member]);
  useEffect(() => { setLinks([]); setUrl(null); setAsking(false); setErr(null); load().catch((e) => setErr(String(e.message))); }, [load]);

  const create = () => {
    setAsking(false); setErr(null);
    postJSON<{ token: string }>("v1/me/briefs", { member, days, confirm: true }, user)
      // after "#", so the token is never sent to a server or written to an access log
      .then((r) => { setUrl(`${window.location.origin}/brief#${r.token}`); return load(); })
      .catch((e) => setErr(String(e.message)));
  };

  return (
    <div aria-label="Share the brief" role="group">
      {err && <div className="err" role="alert">{err}</div>}
      <div className="row">
        <label>Link valid for <select className="cell-input" value={days} onChange={(e) => setDays(Number(e.target.value))}>{[1, 3, 7].map((d) => <option key={d} value={d}>{d} {d === 1 ? "day" : "days"}</option>)}</select></label>
        <button className="btn" onClick={() => setAsking(true)}>Share with a doctor</button>
      </div>
      {asking && (
        <div className="notice">
          <p>Anyone with the link can read this brief (medicines, flags, lab values and questions) until it ends or you remove it.</p>
          <button className="btn primary" onClick={create}>Yes, make the link</button>
          <button className="btn ghost" onClick={() => setAsking(false)}>Not now</button>
        </div>
      )}
      {url && <p className="notice share-link">Copy it now; it is not shown again: <a href={url} target="_blank" rel="noreferrer">{url}</a> <CopyButton text={url} label="Copy link" /></p>}
      {links.map((l) => (
        <div key={l.id} className="row">
          <span>Link ends {when(l.expires_at)} · opened {l.opened} {l.opened === 1 ? "time" : "times"}</span>
          <button className="btn ghost" onClick={() => delJSON(`v1/me/briefs/${l.id}`, user).then(() => { setUrl(null); return load(); }).catch((e) => setErr(String(e.message)))}>Remove link</button>
        </div>
      ))}
    </div>
  );
}
