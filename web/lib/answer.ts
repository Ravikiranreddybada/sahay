// Turns an answer's source marks into readable names, and finds the times a person can book.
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

/** Slot numbers in an answer, so a time can be chosen with one press. */
export const slotsIn = (answer: string): string[] => [...new Set(answer.match(/\bS-\d{3,4}\b/g) ?? [])].slice(0, 6);
