"use client";
import { useState } from "react";
import { Alert, ThumbDown, ThumbUp } from "@/components/Icons";
import { CopyButton } from "@/components/ui/CopyButton";
import { postJSON, type Choice, type TurnResult } from "@/lib/api";
import { aroundList, blocksOf, firstPart, plainAnswer, readAnswer, spansOf, type Block } from "@/lib/answer";
import { readable } from "@/lib/format";
import { Choices } from "./Choices";
import { SourceLine } from "./SourceLine";
import s from "./assistant.module.css";

const Text = ({ text }: { text: string }) => spansOf(text).map((x, i) => (x.strong ? <strong key={i}>{x.text}</strong> : x.text));

function Blocks({ blocks }: { blocks: Block[] }) {
  return blocks.map((b, i) => {
    if (b.kind === "text") return <p key={i}><Text text={b.text} /></p>;
    const items = b.items.map((item, n) => <li key={n}>{item.lead && <strong>{item.lead} </strong>}<span><Text text={item.text} /></span></li>);
    return b.start === null ? <ul key={i}>{items}</ul> : <ol key={i} start={b.start}>{items}</ol>;
  });
}

/** An answer that is still arriving. It has the same shape as the finished one, so nothing jumps at the end. */
export function Draft({ text, part }: { text: string; part: number }) {
  return <div className={s.sahay} aria-hidden><Blocks blocks={firstPart(blocksOf(readAnswer(text).paragraphs), part)} /></div>;
}

type Props = { result: TurnResult; as: string; live: boolean; latest: boolean; open: boolean; part: number; picked?: string; onPick: (choice: Choice) => void };

/** `open`: the choices can still be used. `part`: how much of the text to show now, from 0 to 1. */
export function Reply({ result, as, live, latest, open, part, picked, onPick }: Props) {
  if (result.status === "needs_confirmation") {
    return latest ? null : <div className={s.sahay}><p>{readable(result.pending_action?.summary ?? result.answer)}</p></div>;
  }
  const choices = result.status === "answered" ? result.choices ?? [] : [];
  const { paragraphs } = readAnswer(result.answer);
  const { before, after } = choices.length ? aroundList(paragraphs) : { before: paragraphs, after: [] };
  const urgent = result.intent === "emergency";
  return (
    <div className={urgent ? `${s.sahay} ${s.urgent}` : s.sahay}>
      {urgent && <Alert size={22} />}
      <Blocks blocks={firstPart(blocksOf(before), part)} />
      {!!choices.length && <Choices choices={choices} open={open} picked={picked} onPick={onPick} />}
      <Blocks blocks={blocksOf(after)} />
      {result.handoff_ticket && <p className={s.note}>Care request {result.handoff_ticket}. {live ? "The team of your hospital can see it." : "Nobody staffs this demo."}</p>}
      {urgent && <a className={s.call} href="tel:112">Call 112</a>}
      {part >= 1 && <SourceLine answer={result.answer} citations={result.citations} as={as} />}
      {part >= 1 && !urgent && <Tools result={result} as={as} />}
    </div>
  );
}

function Tools({ result, as }: { result: TurnResult; as: string }) {
  const [rating, setRating] = useState(0);
  const [failed, setFailed] = useState(false);
  async function rate(next: number) {
    setRating(next);
    setFailed(false);
    try {
      await postJSON("v1/feedback", { trace_id: result.trace_id, rating: next }, as);
    } catch {
      setRating(0);
      setFailed(true);
    }
  }
  return (
    <div className={s.tools}>
      <CopyButton text={plainAnswer(result.answer)} label="Copy" className={s.tool} />
      {result.trace_id && (
        <>
          <button type="button" className={s.tool} aria-label="Helpful" title="Helpful" aria-pressed={rating === 1} onClick={() => void rate(1)}><ThumbUp size={16} /></button>
          <button type="button" className={s.tool} aria-label="Not helpful" title="Not helpful" aria-pressed={rating === -1} onClick={() => void rate(-1)}><ThumbDown size={16} /></button>
        </>
      )}
      <span role="status">{failed ? "Your rating was not saved. Try again." : rating ? "Thank you" : ""}</span>
    </div>
  );
}
