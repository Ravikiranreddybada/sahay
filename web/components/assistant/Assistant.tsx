"use client";
import { useEffect, useRef, useState } from "react";
import { Alert, Chevron, Refresh } from "@/components/Icons";
import { inOrg, WORKSPACE, type TurnResult } from "@/lib/api";
import { headline } from "@/lib/answer";
import { nextQuestions, sayChoice } from "@/lib/choices";
import { readable } from "@/lib/format";
import type { Org } from "@/lib/orgs";
import { Composer } from "./Composer";
import { Draft, Reply } from "./Reply";
import { useAssistant, type Turn } from "./useAssistant";
import { useStick } from "./useStick";
import s from "./assistant.module.css";

const PATIENT = "U1001"; // Ananya Rao, a synthetic person with records in every demo organisation
const SLOW_MS = 6000;
const LONGEST_HELLO = 48;
const STEP_TEXT: Record<string, string> = {
  guard_in: "Reading your question", classify: "Looking in your records", plan_tools: "Looking in your records",
  confirm: "Doing what you confirmed", retrieve: "Writing the answer", answer: "Checking the answer", verify: "Checking the answer",
};

type Props = { org: Org; firstMessage?: string; onTurn?: (turn: Turn) => void; focusOnOpen?: boolean; action?: React.ReactNode };

/** The working assistant of one organisation. The demo needs no login: every visitor gets a private copy. A live
 *  client's patient is signed in and sees their own records. `action` is one more control for the header. */
export function Assistant({ org, firstMessage, onTurn, focusOnOpen, action }: Props) {
  const as = org.live ? WORKSPACE : inOrg(PATIENT, org.id);
  const chat = useAssistant(as, firstMessage);
  const box = useRef<HTMLTextAreaElement>(null);
  const { entries, busy, pending, reveal } = chat;
  const asksNotice = chat.needsNotice || !!chat.notice.error;
  const { log, away, look, toEnd, follow } = useStick([entries.length, busy, asksNotice, chat.error, reveal.draft.length].join());

  useEffect(() => { onTurn?.(chat.turn); }, [chat.turn, onTurn]);
  useEffect(() => { if (focusOnOpen) box.current?.focus(); }, [focusOnOpen]);

  // The pressed button goes away with its question, so the keyboard returns to the field. A phone would open its keyboard: not there.
  const toField = () => { if (window.matchMedia("(pointer: fine)").matches) box.current?.focus({ preventScroll: true }); };
  const send = (text: string, shown?: string) => {
    const taken = chat.send(text, shown);
    if (taken) follow();
    return taken;
  };
  const press = (text: string, shown?: string) => { if (send(text, shown)) toField(); };

  const empty = !entries.length;
  const last = entries.at(-1);
  const settled = !busy && !reveal.typing && !asksNotice && last?.role === "sahay" && last.result.status === "answered" && !last.result.choices?.length;
  const next = settled ? nextQuestions(org.prompts, entries.flatMap((e) => (e.role === "you" ? [e.sent] : []))) : [];

  return (
    <section className={s.card} style={{ "--org": org.accent_hex } as React.CSSProperties} aria-label={`${org.name} assistant`}>
      <header className={s.head}>
        <span className={s.mark} aria-hidden>{org.name.charAt(0)}</span>
        <div className={s.who}>
          <h2>{org.name}</h2>
          <p>{org.live ? "AI assistant. It is not a doctor." : "AI assistant · demo · you are Ananya Rao"}</p>
        </div>
        <button type="button" className={s.restart} onClick={() => { chat.restart(); toField(); }} disabled={busy || empty}><Refresh size={16} /> New chat</button>
        {action}
      </header>

      <div className={s.stage} data-empty={empty || undefined}>
        <div className={s.thread}>
          <div className={s.log} ref={log} onScroll={look} role="log" aria-label="Conversation" aria-busy={reveal.typing} tabIndex={0}>
            {empty && <Hello text={org.greeting} />}
            {entries.map((entry, i) => {
              if (entry.role === "you") return <p key={entry.id} className={s.you} data-asked>{entry.text}</p>;
              const latest = i === entries.length - 1, after = entries[i + 1];
              return <Reply key={entry.id} result={entry.result} as={as} live={!!org.live} latest={latest && !busy} open={latest && !busy}
                part={latest ? reveal.part(entry.result.answer) : 1} picked={after?.role === "you" ? after.sent : undefined}
                onPick={(choice) => press(choice.send, sayChoice(choice))} />;
            })}
            {pending && <Confirm result={pending} onDecide={(yes) => { follow(); chat.decide(yes); toField(); }} />}
            {busy && (reveal.draft ? <Draft text={reveal.text} part={reveal.part(reveal.text)} /> : <Working step={chat.turn.steps.at(-1)} />)}
            {chat.error && (
              <div className={s.error} role="alert"><Alert size={18} /><p>{chat.error}</p>
                {chat.canRetry && <button type="button" className={s.quiet} onClick={() => { follow(); chat.retry(); toField(); }}>Try again</button>}</div>
            )}
            {!!next.length && <Prompts label="Ask next" questions={next} onPick={press} />}
          </div>
          {away && <button type="button" className={s.latest} onClick={toEnd} aria-label="Go to the latest message"><Chevron size={20} /></button>}
        </div>

        {asksNotice && (
          <div className={s.notice}>
            <p>{chat.notice.error ?? chat.notice.notice?.text}</p>
            <button type="button" className={s.primary} aria-busy={chat.notice.busy} disabled={chat.notice.busy}
              onClick={() => void (chat.notice.error ? chat.notice.refresh() : chat.notice.accept())}>
              {chat.notice.error ? "Try again" : "I accept"}
            </button>
          </div>
        )}
        <Composer name={org.name} busy={busy} box={box} onSend={send} />
        {empty && <Prompts label="Suggested questions" questions={org.prompts} onPick={press} />}
        <p className={s.foot}>{org.live ? "Answers come from your hospital's records and documents. " : "Synthetic records. Do not enter real health details. "}In an emergency, call 112.</p>
      </div>
    </section>
  );
}

/** The greeting of the organisation. A short first sentence is the headline; the rest explains. */
function Hello({ text }: { text: string }) {
  const { first, rest } = headline(text);
  if (first.length > LONGEST_HELLO) return <div className={s.hello}><p>{text}</p></div>;
  return <div className={s.hello}><p className={s.headline}>{first}</p> {rest && <p>{rest}</p>}</div>;
}

function Prompts({ label, questions, onPick }: { label: string; questions: string[]; onPick: (text: string) => void }) {
  return (
    <ul className={s.prompts} aria-label={label}>
      {questions.map((q) => <li key={q}><button type="button" onClick={() => onPick(q)}>{q}</button></li>)}
    </ul>
  );
}

function Working({ step }: { step?: string }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(timer);
  }, []);
  const text = step ? STEP_TEXT[step] ?? "Reading your question" : slow ? "Still connecting. The first answer can take a minute" : "Reading your question";
  return <p className={s.working}><span aria-hidden />{text}…</p>;
}

function Confirm({ result, onDecide }: { result: TurnResult; onDecide: (yes: boolean) => void }) {
  return (
    <div className={s.confirm} role="group" aria-label="Confirmation needed">
      <p><strong>Please confirm.</strong> {readable(result.pending_action?.summary ?? "")}</p>
      <div>
        <button type="button" className={s.primary} onClick={() => onDecide(true)}>Yes, go ahead</button>
        <button type="button" className={s.quiet} onClick={() => onDecide(false)}>No</button>
      </div>
    </div>
  );
}
