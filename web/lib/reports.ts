// The shapes that backend/sahay/reports and backend/sahay/connections return.
export type ReportItem = {
  label: string; value: string; details: string[]; flag: string; flag_text: string; attention: boolean;
  points: { date: string; value: number; lab: string; flag: string }[]; cells: string[]; more: string[];
};
export type Column = { id: string; label: string };
export type ReportSection = { id: string; title: string; state: "ready" | "empty" | "off" | "unavailable"; message: string; items: ReportItem[]; notes: string[]; sources: string[]; read_from?: string[]; columns: Column[] };
/** What an organisation prints around its reports. Sahay fills nothing in and checks nothing. */
export type Letterhead = {
  address: string; phone: string; email: string; website: string; registration: string; signatory: string; signatory_title: string;
  signatory_registration: string; footer: string; logo: string;
};
export type Identity = { id: string; birth_date: string; sex: string; read: boolean };
export type Report = {
  title: string; organisation: { id: string; name: string; city: string }; patient: string; language: "en" | "hi"; reader: string;
  made_at: string; sections: ReportSection[]; complete: boolean; sources: string[]; safety: string; data: "demo" | "live";
  identity: Identity; number: string; basis: string; letterhead: Letterhead;
};
export type Template = { sections: string[]; language: "en" | "hi"; reader: "patient" | "doctor" };
export type SectionOption = { id: string; title: string; summary: string; available: boolean; has_source: boolean };
export type ReportSetup = {
  title: string; template: Template; default: Template; customised: boolean; sections: SectionOption[];
  languages: Record<string, string>; readers: Record<string, string>; patients: { id: string; name: string }[]; locked: string[]; letterhead: Letterhead;
};

/** Moves one entry up (-1) or down (1). At either end the list stays as it is. */
export function moved(list: string[], id: string, by: -1 | 1): string[] {
  const from = list.indexOf(id), to = from + by;
  if (from < 0 || to < 0 || to >= list.length) return list;
  const next = list.filter((x) => x !== id);
  return [...next.slice(0, to), id, ...next.slice(to)];
}

export const toggled = (list: string[], id: string): string[] => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

export const sameTemplate = (a: Template, b: Template): boolean =>
  a.language === b.language && a.reader === b.reader && a.sections.join() === b.sections.join();

/** The full years between two dates in the form 2026-12-25. Null when the record has no full birth date. */
export function ageOn(birth: string, day: string): number | null {
  if (!/^\d{4}-\d\d-\d\d$/.test(birth) || day < birth) return null;
  return Number(day.slice(0, 4)) - Number(birth.slice(0, 4)) - (day.slice(5, 10) < birth.slice(5, 10) ? 1 : 0);
}

/** A CSS string that cannot end early, whatever a name holds: each sign outside plain letters and numbers is escaped. */
export const cssText = (text: string): string =>
  `"${[...text].map((c) => (/[A-Za-z0-9 ]/.test(c) ? c : `\\${c.codePointAt(0)!.toString(16)} `)).join("")}"`;

export const initials = (name: string): string => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join("");

/** Each flagged line once, for the short list at the top of a report. */
export const flagged = (sections: ReportSection[]): string[] =>
  [...new Set(sections.flatMap((x) => x.items).filter((i) => i.attention).map((i) => `${i.label}: ${i.flag_text}`))];
