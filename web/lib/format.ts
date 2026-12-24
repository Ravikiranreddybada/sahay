const DAY = { day: "numeric", month: "short", year: "numeric" } as const;

/** "2026-12-25" as "25 Dec 2026". An unknown text comes back unchanged. */
export function readableDate(value: string): string {
  const at = new Date(value);
  return Number.isNaN(at.getTime()) ? value : at.toLocaleDateString("en-IN", DAY);
}

/** Server text for reading: dates people know, and a real arrow. Ids that hold a date stay as they are. */
export function readable(text: string): string {
  return text
    .replace(/(?<![\w-])\d{4}-\d{2}-\d{2}(?![\w-])/g, readableDate)
    .replace(/\s->\s/g, " → ");
}
