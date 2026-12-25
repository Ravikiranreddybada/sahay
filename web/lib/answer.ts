// Turns an answer's source marks into readable names.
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

/** The text without its list of times or appointments. The screen shows the same list as cards. */
export const withoutList = (paragraphs: string[]): string[] => paragraphs.filter((p) => !/^- .*\((?:S|BKG)-\d+\)$/.test(p));
