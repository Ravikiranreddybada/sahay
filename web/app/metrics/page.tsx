import type { Metadata } from "next";
import { METRICS } from "@/lib/metrics";

export const metadata: Metadata = { title: "Measured results · Sahay" };

export default function Page() {
  return (
    <main className="page">
      <div className="page-head">
        <h2>What we measured</h2>
        <p className="muted">Only values we ran ourselves, each with its date and where it is recorded. What was not measured is said so.</p>
      </div>
      {METRICS.map((group) => (
        <section key={group.title} className="sheet" aria-label={group.title}>
          <h3>{group.title}</h3>
          <p className="muted">{group.note}</p>
          {group.rows.map((m) => (
            <div key={m.what} className="review">
              <p><strong>{m.value}</strong> · {m.what}</p>
              <p className="muted">{m.setup} · {m.date} · <code>{m.source}</code></p>
            </div>
          ))}
        </section>
      ))}
      <p><a href="/">Back to Sahay</a></p>
    </main>
  );
}
