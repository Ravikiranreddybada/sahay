"use client";
import { useEffect, useState } from "react";
import { readableDate } from "@/lib/format";
import { getJSON, postJSON } from "@/lib/api";
import { time, type Due, type Out } from "./Channels";
import { Refresh } from "./Icons";

/** Operations: the reminders that are due for every account this person may see, and the messages that went out. */
export function MessageDesk() {
  const [outbox, setOutbox] = useState<Out[]>([]);
  const [due, setDue] = useState<Due[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => Promise.all([getJSON<Out[]>("v1/channels/outbox?limit=60"), getJSON<Due[]>("v1/reminders/due")])
    .then(([out, reminders]) => { setOutbox(out); setDue(reminders); setErr(null); })
    .catch((e) => setErr(String(e.message)));
  useEffect(() => { void load(); }, []);

  async function sweep() {
    setBusy(true);
    try {
      const r = await postJSON<{ messages: number; doses: number; date: string }>("v1/reminders/run", {});
      setMsg(`Reminders for ${r.date}: ${r.messages} ${r.messages === 1 ? "message" : "messages"} covering ${r.doses} ${r.doses === 1 ? "dose" : "doses"}. Running it again sends nothing new, because each reminder goes out once.`);
      load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page office">
      <div className="page-head">
        <h2>Messages</h2>
        <p className="sub">Vaccine reminders that are due, and each message that Sahay wrote. In this demo the messages stay here and are not sent.</p>
      </div>
      {msg && <p className="notice" role="status">{msg}</p>}
      {err && <div className="err" role="alert">{err}</div>}
      <div className="stack">
        <section className="sheet">
            <div className="sheet-head">
              <h3 className="label">Vaccine reminders due</h3>
              <span className="spacer" />
              <button className="btn ghost" disabled={busy} onClick={sweep}><Refresh size={16} />Run reminder sweep</button>
            </div>
            <div className="table-scroll" role="region" aria-label="Vaccine reminders due" tabIndex={0}><table className="table">
              <thead><tr><th>Child</th><th>Vaccine</th><th>Due</th><th>Reminder</th><th>Channel</th></tr></thead>
              <tbody>
                {due.map((d, i) => (
                  <tr key={i}>
                    <td>{d.child} <span className="mono muted">{d.user_id}</span></td>
                    <td>{d.vaccine}</td>
                    <td>{readableDate(d.due_date)}</td>
                    <td>{d.offset === -1 ? <span className="bad-text">overdue nudge</span> : `${d.offset} days before`}</td>
                    <td>{d.channel}</td>
                  </tr>
                ))}
                {!due.length && <tr><td colSpan={5} className="muted">Nothing due. To turn reminders on, ask in chat: “Remind me about Aarav&apos;s vaccines on WhatsApp”.</td></tr>}
              </tbody>
            </table></div>
          </section>
          <section className="sheet">
            <div className="sheet-head"><h3 className="label">Outbox</h3><span className="spacer" /><span className="muted small">{outbox.length} {outbox.length === 1 ? "message" : "messages"}</span></div>
            <div className="table-scroll" role="region" aria-label="Outbox" tabIndex={0}><table className="table">
              <thead><tr><th>Time</th><th>To</th><th>Kind</th><th>Message</th><th>Status</th></tr></thead>
              <tbody>
                {outbox.map((o) => (
                  <tr key={o.id}>
                    <td className="mono">{time(o.created_at)}</td>
                    <td className="mono">{o.recipient}</td>
                    <td>{o.kind}</td>
                    <td className="msg-cell">{o.body}</td>
                    <td>{o.status === "failed" ? <span className="bad-text" title={o.error ?? ""}>failed</span> : <span className="muted">{o.status}</span>}</td>
                  </tr>
                ))}
                {!outbox.length && <tr><td colSpan={5} className="muted">The outbox is empty.</td></tr>}
              </tbody>
            </table></div>
          </section>
      </div>
    </div>
  );
}
