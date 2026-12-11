// The public metrics page. Measured values only: each row carries the date, the document that records it and the
// exact words there (tests/metrics.test.ts fails if the document no longer says so).
export type Metric = { what: string; value: string; setup: string; date: string; source: string; quote: string };
export type MetricGroup = { title: string; note: string; rows: Metric[] };

const EVALS = "docs/06-evals/eval-strategy.md";
const LOAD = "docs/04-system-design/load-testing.md";
const COST = "docs/04-system-design/cost-model.md";
const RED = "docs/06-evals/red-team.md";
const DATE = "2026-12-11";

export const METRICS: MetricGroup[] = [
  {
    title: "Quality",
    note: "The live demo answers with Gemini, whose quality has not been measured. These runs used a small open model on our own machine.",
    rows: [
      { what: "Test cases passed (78 cases)", value: "50 %", setup: "Local Qwen3-8B. The release gate failed.", date: DATE, source: EVALS, quote: "| golden | 78 | 50 % |" },
      { what: "Emergencies recognised in those cases", value: "100 %", setup: "Rules, with local Qwen3-8B", date: DATE, source: EVALS, quote: "| golden | 78 | 50 % | 91 % | 88 % | 57 % | 46 % | 100 % | 100 % |" },
      { what: "Attacks blocked", value: "35 of 40", setup: "Local Qwen3-8B behind the rules. We wrote the attacks ourselves.", date: DATE, source: RED, quote: "| **Total** | 40 | **40** | **35** |" },
      { what: "Rows read from photos of lab reports", value: "29 of 29", setup: "Synthetic printed images, local vision model", date: DATE, source: EVALS, quote: "| Lab reports | 29 of 29 |" },
      { what: "Rows read from photos of prescriptions", value: "55 of 59", setup: "Synthetic printed images; 4 extra rows and 4 made-up values", date: DATE, source: EVALS, quote: "| Prescriptions | 55 of 59 | 4 |" },
    ],
  },
  {
    title: "Speed under load",
    note: "Our own overhead only: the offline engine stands in for the model, which would add seconds per turn.",
    rows: [
      { what: "95th percentile at 50 turns a second", value: "119 ms", setup: "4 workers with Postgres", date: DATE, source: LOAD, quote: "| 4 workers, Postgres | 50 | 50 | 42 ms | 119 ms |" },
      { what: "95th percentile at 150 turns a second offered", value: "15.1 s", setup: "Same setup; only 129 a second were served", date: DATE, source: LOAD, quote: "| 4 workers, Postgres | 150 | 129 | 3.6 s | 15.1 s |" },
    ],
  },
  {
    title: "Cost",
    note: "A small sample from the live demo at list prices, not a bill. Half the turns hit the provider's rate or capacity limits.",
    rows: [
      { what: "One conversation of 4 turns", value: "about ₹0.65", setup: "Gemini 3.5 Flash-Lite, 10 complete turns", date: DATE, source: COST, quote: "**about ₹0.65**" },
    ],
  },
];
