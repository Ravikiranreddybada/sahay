"use client";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { useDisclaimer } from "@/components/Disclaimer";
import { streamChat, streamConfirm, type TurnResult } from "@/lib/api";
import { canConfirm } from "@/lib/confirm";
import { useReveal } from "@/lib/reveal";

export const MESSAGE_LIMIT = 2000;
/** `text` is what the person reads, `sent` is what the server got. A chosen time reads better than the id of its slot. */
export type Asked = { text: string; sent: string };
export type Entry = { id: number; role: "you"; text: string; sent: string } | { id: number; role: "sahay"; result: TurnResult };
export type Turn = { steps: string[]; result: TurnResult | null };

const newThread = () => `t-${window.crypto.randomUUID().replaceAll("-", "")}`;
const said = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** One conversation with one organisation. The caller remounts it (key) to change organisation. */
export function useAssistant(as: string, firstMessage?: string) {
  const [entries, setEntries] = useState<Entry[]>([]);
  const [turn, setTurn] = useState<Turn>({ steps: [], result: null });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const reveal = useReveal();
  const [held, setHeld] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null); // a question that got no answer. Never a confirmation: that is a write.
  const notice = useDisclaimer(as);
  const thread = useRef("");
  const running = useRef(false);
  const count = useRef(0);
  const opened = useRef(false);

  const add = (entry: ({ role: "you" } & Asked) | { role: "sahay"; result: TurnResult }) =>
    setEntries((all) => [...all, { ...entry, id: ++count.current }]);
  const onStep = (node: string) => setTurn((t) => ({ ...t, steps: [...t.steps, node] }));

  async function run(work: () => Promise<TurnResult>, original?: string) {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError(null);
    setFailed(null);
    setTurn({ steps: [], result: null });
    reveal.clear();
    try {
      const result = await work();
      if (result.status === "consent_required") {
        setHeld(original ?? null); // ask again by itself once the notice is accepted
        await notice.refresh();
        return;
      }
      add({ role: "sahay", result });
      setTurn((t) => ({ ...t, result }));
    } catch (e) {
      setError(said(e));
      setFailed(original ?? null);
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  const ask = (text: string) => {
    thread.current ||= newThread();
    return run(() => streamChat(as, { thread_id: thread.current, message: text }, onStep, reveal.start), text);
  };

  /** False when the message was not taken, so the caller keeps the text in the box. */
  function send(raw: string, shown?: string): boolean {
    const text = raw.trim();
    if (!text || running.current || held) return false;
    if (Array.from(text).length > MESSAGE_LIMIT) {
      setError(`Please keep a message under ${MESSAGE_LIMIT} characters.`);
      return false;
    }
    add({ role: "you", text: shown ?? text, sent: text });
    void ask(text);
    return true;
  }

  function decide(approved: boolean) {
    if (running.current) return;
    const text = approved ? "Yes, go ahead" : "No, do not do it";
    add({ role: "you", text, sent: text });
    void run(() => streamConfirm(as, { thread_id: thread.current, approved }, onStep, reveal.start));
  }

  /** Asks the question that got no answer again. It is already in the conversation. */
  const retry = () => { if (failed && !running.current) void ask(failed); };

  function restart() {
    if (running.current) return;
    thread.current = "";
    setEntries([]);
    setHeld(null);
    setFailed(null);
    setError(null);
    setTurn({ steps: [], result: null });
    reveal.clear();
  }

  const accepted = !!notice.notice && (!notice.notice.required || notice.notice.accepted);
  const resume = useEffectEvent(() => {
    const text = held;
    if (!text || running.current) return;
    setHeld(null);
    void ask(text);
  });
  useEffect(() => { if (accepted && held && !busy) resume(); }, [accepted, held, busy]);

  const sendFirst = useEffectEvent(() => { if (firstMessage) send(firstMessage); });
  useEffect(() => {
    if (opened.current) return; // effects run twice in development
    opened.current = true;
    sendFirst();
  }, []);

  const last = entries.at(-1);
  const pending = !busy && last?.role === "sahay" && canConfirm(last.result) ? last.result : null;
  return { entries, turn, busy, error, reveal, notice, needsNotice: !!notice.notice?.required && !accepted, pending, canRetry: !!failed, send, decide, retry, restart };
}
