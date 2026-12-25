"use client";

import type { Messages } from "@/lib/i18n";

/** Keep source links together, so they don't interrupt the answer. */
export function Answer({ text, copy, onCite }: { text: string; copy: Messages; onCite?: (trigger: HTMLButtonElement) => void }) {
  const marker = /\[([a-z_][a-z0-9_-]*#[a-z0-9-]+|tool:[a-z_]+)\]/g;
  const labels = [...new Set(Array.from(text.matchAll(marker), (match) => sourceLabel(match[1], copy)))];
  const paragraphs = text.replace(marker, "").replace(/[ \t]+([,.!?])/g, "$1").split(/\n{2,}/);
  return (
    <div className="answer">
      {paragraphs.map((para, i) => <p key={i} className="para">{para.trim()}</p>)}
      {!!labels.length && onCite && <div>
        {labels.map((label) => <button key={label} className="cite" type="button" onClick={(e) => {
          e.stopPropagation();
          onCite(e.currentTarget);
        }}>{label}</button>)}
      </div>}
    </div>
  );
}

export function sourceLabel(id: string, { chat }: Messages) {
  if (!id.startsWith("tool:")) return chat.sourcePolicy;
  if (id.includes("order")) return chat.sourceOrder;
  if (id.includes("medication")) return chat.sourceMedicines;
  if (id.includes("lab")) return chat.sourceLabs;
  return chat.sourceRecords;
}
