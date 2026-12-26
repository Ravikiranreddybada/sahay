"use client";
import { useEffect, useRef, useState } from "react";
import { Alert, Check, Refresh, Send } from "@/components/Icons";
import { inOrg, WORKSPACE, type Choice, type TurnResult } from "@/lib/api";
import { readAnswer, withoutList } from "@/lib/answer";
import type { Org } from "@/lib/orgs";
import { MESSAGE_LIMIT, useAssistant, type Turn } from "./useAssistant";
import s from "./assistant.module.css";

const PATIENT = "U1001"; // Ananya Rao, a synthetic person with records in every demo organisation
const STEP_TEXT: Record<string, string> = {
  guard_in: "Reading your question", classify: "Looking in your records", plan_tools: "Looking in your records",
  confirm: "Doing what you confirmed", retrieve: "Writing the answer", answer: "Checking the answer", verify: "Checking the answer",
};

type Props = { org: Org; firstMessage?: string; onTurn?: (turn: Turn) => void; focusOnOpen?: boolean };

/** The working assistant of one organisation. The demo needs no login: every visitor gets a private copy. A live
 *  client's patient is signed in and sees their own records. */
export function Assistant({ org, firstMessage, onTurn, focusOnOpen }: Props) {
  const chat = useAssistant(org.live ? WORKSPACE : inOrg(PATIENT, org.id), firstMessage);
  const [text, setText] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);

  useEffect(() => { onTurn?.(chat.turn); }, [chat.turn, onTurn]);
  useEffect(() => { if (focusOnOpen) box.current?.focus(); }, [focusOnOpen]);
  useEffect(() => { // scroll the log only, never the page around it
    log.current?.scrollTo({ top: log.current.scrollHeight });
  }, [chat.entries.length, chat.busy, chat.needsNotice, chat.reveal.draft]);

  const submit = () => { if (chat.send(text)) setText(""); };
  const step = STEP_TEXT[chat.turn.steps.at(-1) ?? ""] ?? "Reading your question";

  return (
    <section className={s.card} style={{ "--org": org.accent_hex } as React.CSSProperties} aria-label={`${org.name} assistant`}>
      <header className={s.head}>
        <span className={s.mark} aria-hidden>{org.name.charAt(0)}</span>
        <div className={s.who}>
          <h2>{org.name}</h2>
          <p>{org.live ? "AI assistant. It is not a doctor." : "AI assistant · demo · you are Ananya Rao"}</p>
        </div>
        <button type="button" className={s.restart} onClick={chat.restart} disabled={chat.busy || !chat.entries.length}>
          <Refresh size={16} /> New chat
        </button>
      </header>

      <div className={s.log} ref={log} role="log" aria-label="Conversation" aria-busy={chat.reveal.typing} tabIndex={0}>
        <p className={s.sahay}>{org.greeting}</p>
        {chat.entries.map((entry, i) => entry.role === "you"
          ? <p key={entry.id} className={s.you}>{entry.text}</p>
          : <Reply key={entry.id} live={!!org.live} latest={i === chat.entries.length - 1 && !chat.busy} onPick={chat.send}
              result={i === chat.entries.length - 1 ? { ...entry.result, answer: chat.reveal.view(entry.result.answer ?? "") } : entry.result} />)}
        {chat.pending && <Confirm result={chat.pending} onDecide={chat.decide} />}
        {chat.busy && (chat.reveal.draft
          ? <div className={s.sahay} aria-hidden>{readAnswer(chat.reveal.draft).paragraphs.map((p, i) => <p key={i}>{p}</p>)}</div>
          : <p className={s.working}><span aria-hidden />{step}…</p>)}
        {chat.error && <p className={s.error} role="alert"><Alert size={16} /> {chat.error}</p>}
      </div>

      {(chat.needsNotice || chat.notice.error) && (
        <div className={s.notice}>
          <p>{chat.notice.error ?? chat.notice.notice?.text}</p>
          <button type="button" className={s.primary} aria-busy={chat.notice.busy} disabled={chat.notice.busy}
            onClick={() => void (chat.notice.error ? chat.notice.refresh() : chat.notice.accept())}>
            {chat.notice.error ? "Try again" : "I accept"}
          </button>
        </div>
      )}

      {!chat.entries.length && (
        <ul className={s.prompts} aria-label="Suggested questions">
          {org.prompts.map((p) => <li key={p}><button type="button" onClick={() => chat.send(p)}>{p}</button></li>)}
        </ul>
      )}

      <form className={s.composer} onSubmit={(e) => { e.preventDefault(); submit(); }}>
        <textarea ref={box} rows={1} value={text} maxLength={MESSAGE_LIMIT} aria-label={`Message ${org.name}`} placeholder="Type a question"
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }} />
        <button type="submit" className={s.send} aria-label="Send" disabled={chat.busy || !text.trim()}><Send size={18} /></button>
      </form>
      <p className={s.foot}>{org.live ? "Answers come from your hospital's records and documents. " : "Synthetic records. Do not enter real health details. "}In an emergency, call 112.</p>
    </section>
  );
}

function Reply({ result, live, latest, onPick }: { result: TurnResult; live: boolean; latest: boolean; onPick: (text: string) => boolean }) {
  const { paragraphs, sources } = readAnswer(result.answer);
  const choices = latest && result.status === "answered" ? result.choices ?? [] : [];
  const urgent = result.intent === "emergency";
  if (result.status === "needs_confirmation") return latest ? null : <p className={s.sahay}>{result.pending_action?.summary ?? result.answer}</p>;
  return (
    <div className={urgent ? `${s.sahay} ${s.urgent}` : s.sahay}>
      {(choices.length ? withoutList(paragraphs) : paragraphs).map((p, i) => <p key={i}>{p}</p>)}
      {!!choices.length && (
        <ul className={s.choices} aria-label="Choose one">
          {choices.map((c) => <li key={c.send}><ChoiceCard choice={c} onPick={onPick} /></li>)}
        </ul>
      )}
      {!!sources.length && <p className={s.sources}><Check size={14} /> From: {sources.join(", ")}</p>}
      {result.handoff_ticket && <p className={s.sources}>Care request {result.handoff_ticket}. {live ? "The team of your hospital can see it." : "Nobody staffs this demo."}</p>}
    </div>
  );
}

const MODE_TEXT: Record<string, string> = { in_clinic: "In clinic", video: "Video" };

function ChoiceCard({ choice, onPick }: { choice: Choice; onPick: (text: string) => boolean }) {
  const detail = [choice.title, choice.mode && MODE_TEXT[choice.mode], choice.fee && `₹${choice.fee}`].filter(Boolean).join(" · ");
  return (
    <button type="button" className={s.choice} aria-label={`${choice.action} ${choice.title}, ${choice.when}`} onClick={() => onPick(choice.send)}>
      <span><strong>{choice.when}</strong><small>{detail}</small></span>
      <b aria-hidden>{choice.action}</b>
    </button>
  );
}

function Confirm({ result, onDecide }: { result: TurnResult; onDecide: (yes: boolean) => void }) {
  return (
    <div className={s.confirm} role="group" aria-label="Confirmation needed">
      <p><strong>Please confirm.</strong> {result.pending_action?.summary}</p>
      <div>
        <button type="button" className={s.primary} onClick={() => onDecide(true)}>Yes, go ahead</button>
        <button type="button" className={s.quiet} onClick={() => onDecide(false)}>No</button>
      </div>
    </div>
  );
}
