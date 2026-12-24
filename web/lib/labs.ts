/** True only for a value outside a known range. "no_range" means that nobody gave a range, so it says nothing about the value. */
export const attention = (flag: string | null | undefined): boolean => flag === "high" || flag === "low";
