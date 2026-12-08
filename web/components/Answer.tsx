"use client";

/** Renders inline [source-id] markers as small, clickable source names. */
export function Answer({ text, onCite }: { text: string; onCite?: (id: string) => void }) {
  // Blank lines become paragraph gaps (spaced by CSS) instead of a full empty line.
  const paras = text.split(/\n{2,}/);
  return (
    <p className="answer">
      {paras.map((para, j) => <span key={j} className="para">{renderInline(para, onCite)}</span>)}
    </p>
  );
}

function renderInline(text: string, onCite?: (id: string) => void) {
  const parts = text.split(/(\[[a-z_]+#[a-z0-9-]+\]|\[tool:[a-z_]+\])/g);
  return (
    <>
      {parts.map((p, i) => {
        const m = p.match(/^\[(.+)\]$/);
        // Drop the space before a source chip so it sits against its word, like a footnote.
        if (!m) return <span key={i}>{parts[i + 1]?.startsWith("[") ? p.trimEnd() : p}</span>;
        const id = m[1];
        const isTool = id.startsWith("tool:");
        return (
          <button key={i} className={`cite${isTool ? " tool" : ""}`} title={isTool ? `Live data from ${id.slice(5)}` : `Policy: ${id}`} onClick={(e) => { e.stopPropagation(); onCite?.(id); }}>
            {isTool ? toolSource(id.slice(5)) : id.split("#")[0].replace(/_/g, " ")}
          </button>
        );
      })}
    </>
  );
}

/** "get_order_status" -> "your order": a family reads where the fact came from, not a function name. */
function toolSource(tool: string) {
  const noun = tool.replace(/^(get|check|list|fetch)_/, "").replace(/_(status|list|safety|brief)$/, "").replace(/_/g, " ");
  return `your ${noun} record`;
}
