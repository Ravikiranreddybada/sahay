"use client";

import type { Messages } from "@/lib/i18n";

/** Keep source links together, so they don't interrupt the answer. */
export function Answer({ text, copy, onCite }: { text: string; copy: Messages; onCite?: (trigger: HTMLButtonElement, id: string) => void }) {
  const marker = /\[([a-z_][a-z0-9_-]*#[a-z0-9-]+|tool:[a-z_]+)\]/g;
  // One link for each kind of source. It opens the first source of that kind.
  const links = new Map<string, string>();
  for (const [, id] of text.matchAll(marker)) {
    const label = sourceLabel(id, copy);
    if (!links.has(label)) links.set(label, id);
  }
  const paragraphs = text.replace(marker, "").replace(/[ \t]+([,.!?])/g, "$1").split(/\n{2,}/);
  return (
    <div className="answer">
      {paragraphs.map((para, i) => <p key={i} className="para">{para.trim()}</p>)}
      {!!links.size && onCite && <div className="cites">
        {[...links].map(([label, id]) => <button key={label} className="cite" type="button" onClick={(e) => {
          e.stopPropagation();
          onCite(e.currentTarget, id);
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
