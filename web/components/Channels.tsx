"use client";
import { readableDate } from "@/lib/format";
import { useEffect, useState } from "react";
import { Phone, Refresh, Send } from "./Icons";
import { delJSON, getJSON, postJSON } from "@/lib/api";

type Out = { id: string; channel: string; recipient: string; user_id: string | null; kind: string; body: string; status: string; error: string | null; created_at: number };
type Due = { user_id: string; channel: string; child: string; vaccine: string; due_date: string; days: number; offset: number };

const QUICK = ["Where is my order ORD-1042?", "Cancel order ORD-1043", "NO", "Remind me about Aarav's vaccines on WhatsApp", "Seene mein dard ho raha hai"];
/** A write is confirmed only with the fresh code printed in that prompt. */
const confirmReply = (body: string) => {
  const code = body.match(/YES (\d{6})/)?.[1];
  return code ? `YES ${code}` : "YES";
};
const time = (s: number) => new Date(s * 1000).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });

/** The signed-in member's linked numbers: get a one-time code, or unlink. */
function Linking({ user, canTry, onTry }: { user: string; canTry: boolean; onTry: (text: string) => void }) {
  const [numbers, setNumbers] = useState<string[] | null>(null);
  const [code, setCode] = useState<{ send: string; expires_in_s: number } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const load = () => getJSON<{ numbers: string[] }>("v1/me/whatsapp", user)
    .then((r) => { setNumbers(r.numbers); setErr(null); })
    .catch((e) => setErr(String(e.message)));
  useEffect(() => { setCode(null); setNumbers(null); load(); }, [user]); // eslint-disable-line react-hooks/exhaustive-deps

  const act = (work: Promise<unknown>) => work.catch((e) => setErr(e instanceof Error ? e.message : String(e)));
  return (
    <section className="sheet" aria-label="Your numbers">
      <div className="sheet-head">
        <h3 className="label">Your numbers</h3>
        <span className="spacer" />
        <button className="btn ghost" onClick={load}><Refresh size={16} />Refresh</button>
      </div>
      {err && <div className="err" role="alert">{err}</div>}
      {numbers && (numbers.length
        ? <ul>{numbers.map((n) => <li key={n} className="mono">{n}</li>)}</ul>
        : <p className="muted">No number is linked to your account.</p>)}
      <div className="row">
        <button className="btn primary" onClick={() => act(postJSON<{ send: string; expires_in_s: number }>("v1/me/whatsapp/link-code", {}, user).then(setCode))}>Get a link code</button>
        {!!numbers?.length && <button className="btn" onClick={() => act(delJSON("v1/me/whatsapp", user).then(() => { setCode(null); return load(); }))}>Unlink all</button>}
      </div>
      {code && (
        <p className="notice" role="status">
          From the phone you want to link, send <b className="mono">{code.send}</b> within {Math.round(code.expires_in_s / 60)} minutes.
          {canTry && <> This demo has no real WhatsApp number: <button type="button" className="chip" onClick={() => onTry(code.send)}>Send it from the spare number</button></>}
        </p>
      )}
    </section>
  );
}

export function Channels({ user }: { user: string }) {
  const [phones, setPhones] = useState<{ phone: string; who: string }[]>([]);
  const [phone, setPhone] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [outbox, setOutbox] = useState<Out[]>([]);
  const [due, setDue] = useState<Due[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [sent, setSent] = useState<{ phone: string; text: string; at: number }[]>([]);

  const load = () => {
    getJSON<Out[]>("v1/channels/outbox?limit=60").then((o) => { setOutbox(o); setErr(null); }).catch((e) => setErr(String(e.message)));
    getJSON<Due[]>("v1/reminders/due").then(setDue).catch(() => undefined);
  };
  useEffect(() => {
    getJSON<{ phone: string; who: string }[]>("v1/channels/whatsapp/numbers")
      .then((list) => { setPhones(list); setPhone(list[0]?.phone ?? ""); load(); })
      .catch((e) => setErr(String(e.message)));
  }, []);

  async function send(t: string, from: string = phone) {
    if (!t.trim() || busy || !from) return;
    setBusy(true);
    setMsg(null);
    try {
      setSent((s) => [...s, { phone: from, text: t, at: Date.now() / 1000 }]);
      await postJSON("v1/channels/whatsapp/simulate", { phone: from, text: t });
      setText("");
      load();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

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

  // The unlinked entry the server lists for trying the linking step.
  const spare = phones.find((p) => /not linked|unlinked/i.test(p.who))?.phone;
  const tryLink = (t: string) => { if (spare) { setPhone(spare); send(t, spare); } };

  // Interleave what was typed here (this session) with Sahay's replies from the outbox.
  const thread = [
    ...sent.filter((s) => s.phone === phone).map((s) => ({ id: `in-${s.at}`, at: s.at, mine: true, body: s.text, kind: "" })),
    ...outbox.filter((o) => o.recipient === phone).map((o) => ({ id: o.id, at: o.created_at, mine: false, body: o.body, kind: o.kind })),
  ].sort((a, b) => a.at - b.at);

  return (
    <div className="page">
      <div className="page-head">
        <h2>WhatsApp</h2>
        <p className="sub">Messages on WhatsApp get the same care as the web chat: urgent signs are flagged, and nothing changes without your yes. In this demo, replies stay in the outbox below and are not sent.</p>
      </div>
      {msg && <p className="notice" role="status">{msg}</p>}
      {err && <div className="err" role="alert">{err}</div>}
      <div className="split">
        <section className="sheet wa">
          <div className="sheet-head">
            <Phone size={16} />
            <h3 className="label">Simulator</h3>
            <span className="spacer" />
            <select value={phone} onChange={(e) => setPhone(e.target.value)} className="select" aria-label="From number">
              {phones.map((p) => <option key={p.phone} value={p.phone}>+{p.phone} · {p.who}</option>)}
            </select>
          </div>
          <div className="wa-thread" aria-live="polite">
            {!thread.length && !err && <p className="muted">{phone ? "No messages with this number yet. Send one below." : "Loading your demo numbers…"}</p>}
            {thread.map((o) => (
              <div key={o.id} className={`wa-msg${o.mine ? " mine" : ""}${o.kind === "confirm" ? " confirm" : ""}`}>
                {!o.mine && o.kind && <span className="wa-kind">{o.kind}</span>}
                <p>{o.body}</p>
                <span className="wa-time mono">{time(o.at)}</span>
                {o.kind === "confirm" && (
                  <div className="row">
                    <button className="btn primary" disabled={busy} onClick={() => send(confirmReply(o.body))}>Yes, go ahead</button>
                    <button className="btn" disabled={busy} onClick={() => send("NO")}>No</button>
                  </div>
                )}
              </div>
            ))}
          </div>
          <form onSubmit={(e) => { e.preventDefault(); send(text); }} className="composer slim">
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a WhatsApp message…" aria-label="WhatsApp message" maxLength={2000} />
            <button className="btn primary" aria-busy={busy} disabled={busy || !phone || !text.trim()}><Send size={16} />Send</button>
          </form>
          <div className="chips">
            {QUICK.map((q) => <button key={q} className="chip" disabled={busy || !phone} onClick={() => send(q)}>{q}</button>)}
          </div>
        </section>

        <div className="stack">
          <Linking user={user} canTry={!!spare} onTry={tryLink} />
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
    </div>
  );
}
