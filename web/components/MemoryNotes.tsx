"use client";
import { useCallback, useEffect, useState } from "react";
import { delJSON, getJSON, postJSON } from "@/lib/api";

type Note = { id: string; text: string; created_at: number };

/** Everything Sahay remembers about this person across chats: only what they typed here, each one removable. */
export function MemoryNotes({ user }: { user: string }) {
  const [notes, setNotes] = useState<Note[]>([]);
  const [limit, setLimit] = useState(10);
  const [text, setText] = useState("");
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(() => getJSON<{ notes: Note[]; limit: number }>("v1/me/memory", user).then((r) => { setNotes(r.notes); setLimit(r.limit); }), [user]);
  useEffect(() => { setNotes([]); setText(""); setErr(null); load().catch((e) => setErr(String(e.message))); }, [load]);

  const run = (action: () => Promise<unknown>) => {
    setErr(null);
    action().then(load).catch((e) => setErr(String(e.message)));
  };

  return (
    <section className="block" aria-label="What Sahay remembers">
      <h3 className="section-head">What Sahay remembers</h3>
      <p className="muted">Preferences you want kept across chats, such as how to address you. They are not medical records, and an emergency is handled the same with or without them.</p>
      {err && <div className="err" role="alert">{err}</div>}
      {!notes.length && <p className="muted">Nothing saved.</p>}
      {notes.map((n) => (
        <div key={n.id} className="row review">
          <span>{n.text}</span>
          <button className="btn ghost" aria-label={`Forget: ${n.text}`} onClick={() => run(() => delJSON(`v1/me/memory/${n.id}`, user))}>Forget</button>
        </div>
      ))}
      {notes.length < limit && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); run(() => postJSON("v1/me/memory", { text }, user).then(() => setText(""))); }}>
          <label>Something to remember <input className="cell-input" value={text} minLength={3} maxLength={200} required onChange={(e) => setText(e.target.value)} /></label>
          <button className="btn">Remember</button>
        </form>
      )}
    </section>
  );
}
