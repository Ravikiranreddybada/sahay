"use client";
import { useEffect, useState } from "react";
import { getJSON } from "@/lib/api";

type Request = { ticket_id: string; status: "open" | "resolved"; urgent: boolean; created_at: number; replies: { at: number; message: string }[] };

/** The member's handoff tickets, with their status and anything the care team wrote back. */
export function CareRequests({ user, changed }: { user: string; changed: number }) {
  const [items, setItems] = useState<Request[]>([]);
  const load = () => getJSON<Request[]>("v1/me/handoffs", user).then((r) => setItems(Array.isArray(r) ? r : [])).catch(() => undefined);
  useEffect(() => { setItems([]); }, [user]);
  useEffect(() => { load(); }, [user, changed]); // eslint-disable-line react-hooks/exhaustive-deps

  // while a ticket is open and this page is in view, look for a reply every 15 seconds.
  // A forgotten background tab must not keep the server and its database awake.
  const waiting = items.some((r) => r.status === "open");
  useEffect(() => {
    if (!waiting) return;
    const check = () => { if (!document.hidden) load(); };
    const timer = setInterval(check, 15_000);
    document.addEventListener("visibilitychange", check);
    return () => { clearInterval(timer); document.removeEventListener("visibilitychange", check); };
  }, [user, waiting]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!items.length) return null;
  const replies = items.reduce((n, r) => n + r.replies.length, 0);
  return (
    <details className="care-requests" onToggle={(e) => { if (e.currentTarget.open) load(); }}>
      <summary>Care requests ({items.length}){replies ? ` · ${replies} ${replies === 1 ? "reply" : "replies"}` : ""}</summary>
      <ul>
        {items.map((r) => (
          <li key={r.ticket_id}>
            <p><span className="mono">{r.ticket_id}</span> · {r.urgent ? "emergency · " : ""}{r.status === "open" ? "open" : "closed"}
              {" · "}{new Date(r.created_at * 1000).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}</p>
            {r.replies.length
              ? r.replies.map((x) => <p key={x.at} className="care-reply">{x.message}</p>)
              : <p className="muted small">No reply yet.</p>}
          </li>
        ))}
      </ul>
      <button type="button" className="btn ghost" onClick={load}>Check for replies</button>
    </details>
  );
}
