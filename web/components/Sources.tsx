"use client";
import { useEffect, useEffectEvent, useState } from "react";
import { sourceLabel } from "./Answer";
import { Activity, Alert, Book, Chevron, Heart, Sheet } from "./Icons";
import { Expand } from "./ui/Motion";
import { Skeleton } from "./ui/Skeleton";
import { getJSON, type Tool, type TurnResult } from "@/lib/api";
import { readable, readableDate } from "@/lib/format";
import type { Messages } from "@/lib/i18n";

type Passage = { id: string; title: string; section: string; text: string; version: string; stale: boolean; review_by: string | null };
type Loaded = { passage?: Passage; error?: string };

const words = (slug: string) => { const s = slug.replace(/[-_]+/g, " ").trim(); return s.charAt(0).toUpperCase() + s.slice(1); };
const isHealth = (id: string) => /medication|lab|interaction|appointment|brief/.test(id);

/** What the assistant asked a record system for, in the person's words: "ORD-1042", "Papa". */
export function lookedUp(tool: Tool | undefined): string {
  return Object.values(tool?.args ?? {}).filter((v) => typeof v === "string" || typeof v === "number").map((v) => readable(String(v))).join(" · ");
}

/** The evidence behind one answer. A document opens at the exact passage; a record says what was looked up. */
export function Sources({ result, picked, user, copy, onHealth }: { result: TurnResult | null; picked: { id: string } | null; user: string; copy: Messages; onHealth: () => void }) {
  const t = copy.chat;
  const [open, setOpen] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<Record<string, Loaded>>({});
  const cited = [...new Set(result?.citations ?? [])];
  const documents = cited.filter((id) => !id.startsWith("tool:"));
  const records = cited.filter((id) => id.startsWith("tool:"));

  function load(id: string) {
    if (loaded[id]?.passage) return;
    setLoaded((all) => ({ ...all, [id]: {} }));
    getJSON<Passage>(`v1/chat/sources?id=${encodeURIComponent(id)}`, user)
      .then((passage) => setLoaded((all) => ({ ...all, [id]: { passage } })))
      .catch((e) => setLoaded((all) => ({ ...all, [id]: { error: e instanceof Error ? e.message : String(e) } })));
  }
  function show(id: string) { setOpen(id); if (!id.startsWith("tool:")) load(id); }
  const showPicked = useEffectEvent((id: string) => { if (cited.includes(id)) show(id); });
  useEffect(() => { if (picked) showPicked(picked.id); }, [picked]);

  if (!cited.length) return <p className="muted small">{result ? t.noSources : t.sourcesHelp}</p>;
  return (
    <div className="sources">
      {!!documents.length && <h4 className="label">{t.fromDocuments}</h4>}
      {documents.map((id) => {
        const [doc, section = ""] = id.split("#");
        const { passage, error } = loaded[id] ?? {};
        const isOpen = open === id;
        const old = passage?.stale ?? result?.stale_sources?.some((s) => id.startsWith(s));
        return (
          <div key={id} className="source" data-open={isOpen}>
            <button type="button" className="source-top" aria-expanded={isOpen} aria-controls={`source-${id}`} onClick={() => (isOpen ? setOpen(null) : show(id))}>
              <span className="source-ico"><Book size={17} /></span>
              <span className="source-name"><b>{passage?.title ?? words(doc)}</b><span>{passage?.section ?? words(section)}</span></span>
              <Chevron size={16} />
            </button>
            {old && <p className="source-old"><Alert size={14} />{t.stale}</p>}
            <Expand open={isOpen} id={`source-${id}`} className="source-body">
              {error ? <p className="bad-text small" role="alert">{error}</p>
                : passage ? <>
                  <blockquote>{passage.text}</blockquote>
                  <p className="muted small">{t.version} {passage.version}{passage.review_by && <> · {t.reviewBy} {readableDate(passage.review_by)}</>}</p>
                </> : <Skeleton label={t.openingPassage} lines={3} />}
            </Expand>
          </div>
        );
      })}
      {!!records.length && <h4 className="label">{t.fromRecords}</h4>}
      {records.map((id) => {
        const tool = result?.tools?.find((x) => `tool:${x.tool}` === id);
        const what = lookedUp(tool);
        const Icon = isHealth(id) ? (id.includes("lab") ? Activity : Heart) : Sheet;
        return (
          <div key={id} className="source" data-picked={open === id}>
            <div className="source-top">
              <span className="source-ico"><Icon size={17} /></span>
              <span className="source-name"><b>{sourceLabel(id, copy)}</b>
                {what && <span>{t.lookedUp}: {what}</span>}
                {tool && !tool.ok && <span>{t.notFound}</span>}
              </span>
            </div>
            {isHealth(id) && <button type="button" className="link source-go" onClick={onHealth}>{t.openHealth}</button>}
          </div>
        );
      })}
    </div>
  );
}
