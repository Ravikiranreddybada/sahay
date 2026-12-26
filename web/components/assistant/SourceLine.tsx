"use client";
import { useId, useState } from "react";
import { getJSON } from "@/lib/api";
import { sourceLinks } from "@/lib/answer";
import { readableDate } from "@/lib/format";
import s from "./assistant.module.css";

type Passage = { title: string; section: string; text: string; version: string; stale: boolean; review_by: string | null };
type Loaded = { passage?: Passage; error?: string };

/** Where an answer came from. A document opens at the exact passage, under the answer. */
export function SourceLine({ answer, citations, as }: { answer: string; citations: string[]; as: string }) {
  const panel = useId();
  const [open, setOpen] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<Record<string, Loaded>>({});
  const links = sourceLinks(answer, citations);
  if (!links.length) return null;

  function toggle(id: string) {
    setOpen(open === id ? null : id);
    if (open === id || loaded[id]?.passage) return;
    setLoaded((all) => ({ ...all, [id]: {} }));
    getJSON<Passage>(`v1/chat/sources?id=${encodeURIComponent(id)}`, as)
      .then((passage) => setLoaded((all) => ({ ...all, [id]: { passage } })))
      .catch((e) => setLoaded((all) => ({ ...all, [id]: { error: e instanceof Error ? e.message : String(e) } })));
  }
  const { passage, error } = (open && loaded[open]) || {};
  return (
    <>
      <p className={s.sources}>From: {links.map(({ name, passage: id }, i) => (
        <span key={name}>{i > 0 && " "}{id
          ? <button type="button" aria-expanded={open === id} aria-controls={open === id ? panel : undefined} onClick={() => toggle(id)}>{name}</button>
          : <span className={s.record}>{name}</span>}</span>
      ))}</p>
      {open && (
        <div id={panel} className={s.passage} role="status">
          {error ? <p>{error}</p> : !passage ? <p>Opening the passage…</p> : (
            <>
              <p><strong>{passage.title}</strong></p>
              <blockquote>{passage.text}</blockquote>
              <p className={s.version}>{passage.stale && "This document is past its review date. "}Version {passage.version}{passage.review_by && `. Next review: ${readableDate(passage.review_by)}`}</p>
            </>
          )}
        </div>
      )}
    </>
  );
}
