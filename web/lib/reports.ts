// The shapes that backend/sahay/reports and backend/sahay/connections return.
export type ReportItem = {
  label: string; value: string; details: string[]; flag: string; flag_text: string; attention: boolean;
  points: { date: string; value: number; lab: string; flag: string }[];
};
export type ReportSection = { id: string; title: string; state: "ready" | "empty" | "off" | "unavailable"; message: string; items: ReportItem[]; notes: string[]; sources: string[]; read_from?: string[] };
export type Report = {
  title: string; organisation: { id: string; name: string; city: string }; patient: string; language: "en" | "hi"; reader: string;
  made_at: string; sections: ReportSection[]; complete: boolean; sources: string[]; safety: string; data: "demo" | "live";
};
export type Template = { sections: string[]; language: "en" | "hi"; reader: "patient" | "doctor" };
export type SectionOption = { id: string; title: string; summary: string; available: boolean };
export type ReportSetup = {
  title: string; template: Template; default: Template; customised: boolean; sections: SectionOption[];
  languages: Record<string, string>; readers: Record<string, string>; patients: { id: string; name: string }[]; locked: string[];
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
