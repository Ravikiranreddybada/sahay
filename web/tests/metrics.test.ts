import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";
import { METRICS } from "@/lib/metrics";

test("every published value is still what its source document records", () => {
  const rows = METRICS.flatMap((g) => g.rows);
  expect(rows.length).toBeGreaterThan(5);
  for (const m of rows) {
    expect(readFileSync(join(process.cwd(), "..", m.source.split("#")[0]), "utf8"), m.what).toContain(m.quote);
    expect(m.date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  }
});
