export function scorecardSummary(scorecard: Record<string, boolean>): { passed: number; total: number } {
  const values = Object.values(scorecard);
  return { passed: values.filter(Boolean).length, total: values.length };
}
