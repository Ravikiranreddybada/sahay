"use client";
import { useEffect, useRef, useState } from "react";
import { askWidget, publicJSON } from "@/lib/api";
import { said } from "@/lib/workspace";
import s from "./widget.module.css";

type Line = { id: number; from: "visitor" | "assistant"; text: string; emergency?: boolean; sources?: string[]; failed?: boolean };
const MAX = 600;

/** The chat inside a client's website. It keeps nothing: a reload starts again. */
export function WidgetChat({ id }: { id: string }) {
  const [site, setSite] = useState<{ name: string; accent_hex: string } | null>(null);
  const [gone, setGone] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => { publicJSON<{ name: string; accent_hex: string }>(`v1/widget/${encodeURIComponent(id)}`).then(setSite).catch(() => setGone(true)); }, [id]);
  useEffect(() => { end.current?.scrollIntoView({ block: "end" }); }, [lines, busy]);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const message = text.trim();
    if (!message || busy) return;
    const add = (line: Omit<Line, "id">) => setLines((all) => [...all, { ...line, id: all.length }]);
    add({ from: "visitor", text: message });
    setText("");
    setBusy(true);
    try {
      const got = await askWidget(id, message);
      add({ from: "assistant", text: got.answer, emergency: got.emergency, sources: got.sources });
    } catch (error) {
      add({ from: "assistant", text: said(error), failed: true });
      setText(message);
    } finally {
      setBusy(false);
    }
  }

  if (gone) return <main className={s.chat}><p className={s.note}>This chat is not available. In an emergency, call 112.</p></main>;
  return (
    <main className={s.chat} style={{ "--accent": site?.accent_hex ?? "#0f5c55" } as React.CSSProperties}>
      <header><h1>{site?.name ?? "Chat"}</h1><p>Answers come from approved documents. This is not a doctor. In an emergency, call 112.</p></header>
      <div className={s.lines} role="log" aria-label="Conversation" tabIndex={0}>
        {!lines.length && <p className={s.note}>Ask about opening hours, services or prices. Do not write health details or your phone number. We cannot see your records here.</p>}
        {lines.map((line) => (
          <div key={line.id} className={s.line} data-from={line.from} data-emergency={line.emergency || undefined}>
            <span className="sr-only">{line.from === "visitor" ? "You: " : "Assistant: "}</span>
            <p>{line.text}</p>
            {!!line.sources?.length && <small>From: {line.sources.join(", ")}</small>}
          </div>
        ))}
        {busy && <p className={s.note} role="status">Looking in the documents…</p>}
        <div ref={end} />
      </div>
      <form onSubmit={(e) => void send(e)}>
        <label className="sr-only" htmlFor="question">Your question</label>
        <input id="question" value={text} maxLength={MAX} autoComplete="off" placeholder="Your question" onChange={(e) => setText(e.target.value)} />
        <button type="submit" disabled={busy || !text.trim()}>Ask</button>
      </form>
    </main>
  );
}
