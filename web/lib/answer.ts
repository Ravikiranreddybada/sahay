import { readable } from "./format";

// Turns an answer's source marks into readable names, and its text into paragraphs and lists.
const MARK = /\[((?:[a-z0-9_-]+#[a-z0-9-]+)|(?:tool:[a-z_]+))\]/g;
const TOOL_SOURCES: [RegExp, string][] = [
  [/claim|network/, "Claim records"], [/slot|appointment|consult/, "Appointment book"], [/lab/, "Lab records"],
  [/medic|refill|brief/, "Medicine records"], [/vaccin|surgery|reminder/, "Care plan"], [/order/, "Order records"],
];
const ORG_PREFIX = /^(?:sunrise|greenleaf|bluebell|harborline)_/;

const words = (slug: string) => {
  const text = slug.replace(/[-_]+/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
};

export function sourceName(id: string): string {
  if (id.startsWith("tool:")) return TOOL_SOURCES.find(([match]) => match.test(id))?.[1] ?? "Your records";
  const [doc, section = ""] = id.split("#");
  if (doc.startsWith("medlineplus_")) return `MedlinePlus: ${words(doc.slice("medlineplus_".length)).toLowerCase()}`;
  return words(section || doc.replace(ORG_PREFIX, ""));
}

/** The text without its marks, and the names of the sources it used. */
export function readAnswer(answer: string): { paragraphs: string[]; sources: string[] } {
  const sources = [...new Set(Array.from(answer.matchAll(MARK), (m) => sourceName(m[1])))];
  const paragraphs = answer.replace(MARK, "").replace(/[ \t]+([,.;!?])/g, "$1").split(/\n+/).map((p) => p.trim()).filter(Boolean);
  return { paragraphs, sources };
}

/** The sources of an answer. A document has a passage to open; a record has only its name.
 *  An answer that a tool wrote has no marks in its text: then the list of the turn says what was read. */
export function sourceLinks(answer: string, citations: string[] = []): { name: string; passage: string | null }[] {
  const links = new Map<string, string | null>();
  const marks = Array.from(answer.matchAll(MARK), (m) => m[1]);
  for (const id of marks.length ? marks : citations) if (!links.has(sourceName(id))) links.set(sourceName(id), id.startsWith("tool:") ? null : id);
  return [...links].map(([name, passage]) => ({ name, passage }));
}

/** The text before and after the list of times or appointments. The screen shows cards in place of the list. */
export function aroundList(paragraphs: string[]): { before: string[]; after: string[] } {
  const isSlot = (p: string) => /^- .*\((?:S|BKG)-\d+\)$/.test(p);
  const first = paragraphs.findIndex(isSlot);
  if (first < 0) return { before: paragraphs, after: [] };
  return { before: paragraphs.slice(0, first), after: paragraphs.slice(first).filter((p) => !isSlot(p)) };
}

export type Item = { lead?: string; text: string };
export type Block = { kind: "text"; text: string } | { kind: "list"; start: number | null; items: Item[] };

const LONGEST_LEAD = 70;
// The end of a sentence, but not the dot of "Dr. Gupta".
const SENTENCE_END = /(?<!\b(?:Dr|Mr|Mrs|Ms|St|No|vs|approx))[.!?]\s+(?=\p{Lu})/u;
const ONE_LETTER = /(?:^|[^\p{L}\p{M}])\p{L}$/u; // "Dr. K" of "Dr. K. Rao", or "Vitamin D": the dot after it can mean two things
const ANY_STOP = /(?<!\b(?:Dr|Mr|Mrs|Ms|St|No|vs|approx))[.!?।]\s/u;
const balanced = (text: string) => text.split("(").length === text.split(")").length;

/** A greeting as a headline and the rest. All of it is the headline when the end of the first sentence is not certain. */
export function headline(text: string): { first: string; rest: string } {
  const end = text.match(SENTENCE_END);
  if (!end || ONE_LETTER.test(text.slice(0, end.index))) return { first: text, rest: "" };
  const at = (end.index ?? 0) + 1;
  return { first: text.slice(0, at), rest: text.slice(at).trim() };
}

/** "Glycomet 500 (metformin) - 1 tablet" has a name and a detail. "1 - 2 tablets" is a range: it stays whole. */
function itemOf(text: string): Item {
  const at = text.indexOf(" - ");
  const isRange = /\d$/.test(text.slice(0, at)) && /^\d/.test(text.slice(at + 3));
  return at > 0 && at <= LONGEST_LEAD && !isRange ? { lead: text.slice(0, at), text: text.slice(at + 3) } : { text };
}

/** "Lead: a; b; c. More." as a lead, a list and the rest. Null when the text is not clearly a list. */
function listInside(text: string): Block[] | null {
  const [, lead, body] = text.match(/^([^:;.!?]{2,70}:) (.+)$/s) ?? [];
  const parts = body?.split("; ") ?? [];
  if (parts.length < 2) return null;
  const last = parts[parts.length - 1], end = last.match(SENTENCE_END);
  const items = [...parts.slice(0, -1), end ? last.slice(0, end.index) : last.replace(/\.$/, "")];
  if (items.some((i) => !i.trim() || !balanced(i) || ANY_STOP.test(i)) || (end && ONE_LETTER.test(items[items.length - 1]))) return null;
  const rest = end ? last.slice((end.index ?? 0) + end[0].length) : "";
  return [{ kind: "text", text: lead }, { kind: "list", start: null, items: items.map(itemOf) }, ...(rest ? [{ kind: "text" as const, text: rest }] : [])];
}

/** The paragraphs of an answer as text and lists. The words stay the same: only the shape and the dates change. */
export function blocksOf(paragraphs: string[]): Block[] {
  return paragraphs.map(readable).reduce<Block[]>((blocks, text) => {
    const [, mark, body] = text.match(/^([-•*]|\d{1,2}[.)])\s+(.+)$/s) ?? [];
    if (!mark) return [...blocks, ...(listInside(text) ?? [{ kind: "text" as const, text }])];
    const start = /^\d/.test(mark) ? parseInt(mark, 10) : null;
    const before = blocks.at(-1);
    if (before?.kind === "list" && (before.start === null) === (start === null)) {
      return [...blocks.slice(0, -1), { ...before, items: [...before.items, itemOf(body)] }];
    }
    return [...blocks, { kind: "list", start, items: [itemOf(body)] }];
  }, []);
}

const wordsOf = (text = "") => text.match(/\S+\s*/g) ?? [];

/** The first part (0 to 1) of the blocks, in whole words. The shape is final from the first word, so nothing jumps. */
export function firstPart(blocks: Block[], part: number): Block[] {
  if (part >= 1) return blocks;
  const all = blocks.flatMap((b) => (b.kind === "text" ? [b.text] : b.items.flatMap((i) => [i.lead ?? "", i.text])));
  let left = Math.ceil(all.reduce((n, text) => n + wordsOf(text).length, 0) * part);
  const take = (text: string) => {
    const got = wordsOf(text).slice(0, left);
    left -= got.length;
    return got.join("");
  };
  return blocks.flatMap((b): Block[] => {
    if (left <= 0) return [];
    if (b.kind === "text") return [{ ...b, text: take(b.text) }];
    return [{ ...b, items: b.items.flatMap((i) => (left <= 0 ? [] : [{ ...(i.lead ? { lead: take(i.lead) } : {}), text: take(i.text) }])) }];
  });
}

/** Text with its **bold** words apart. */
export const spansOf = (text: string): { text: string; strong?: true }[] =>
  text.split(/\*\*(.+?)\*\*/g).flatMap((part, i) => (!part ? [] : i % 2 ? [{ text: part, strong: true as const }] : [{ text: part }]));

/** The answer as plain text, for the clipboard. */
export const plainAnswer = (answer: string): string => readAnswer(answer).paragraphs.map(readable).join("\n").replaceAll("**", "");
