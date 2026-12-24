const DAY = { day: "numeric", month: "short", year: "numeric" } as const;

const DATE_ONLY = /^\d{4}-\d{2}-\d{2}$/;

/** "2026-12-25" as "25 Dec 2026". A date without a time is the same day in every time zone. An unknown text comes back unchanged. */
export function readableDate(value: string): string {
  const at = new Date(value);
  return Number.isNaN(at.getTime()) ? value : at.toLocaleDateString("en-IN", DATE_ONLY.test(value) ? { ...DAY, timeZone: "UTC" } : DAY);
}

/** Server text for reading: dates people know, and a real arrow. Ids that hold a date stay as they are. */
export function readable(text: string): string {
  return text
    .replace(/(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])/g, readableDate)
    .replace(/\s->\s/g, " → ");
}
