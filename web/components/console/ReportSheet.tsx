import { sourceName } from "@/lib/answer";
import type { Report, ReportItem, ReportSection } from "@/lib/reports";
import s from "./report.module.css";

const FIXED = {
  en: { for: "For", made: "Made on", sources: "Sources", from: "Read from", demo: "Synthetic demo data", partial: "This report is not complete. Some records could not be shown." },
  hi: { for: "नाम", made: "तारीख", sources: "स्रोत", from: "यहाँ से पढ़ा गया", demo: "नकली डेमो डेटा", partial: "यह रिपोर्ट पूरी नहीं है। कुछ रिकॉर्ड नहीं दिखाए जा सके।" },
};

/** One report, on the screen and on paper. The name, the date, the sources and the safety note are always drawn. */
export function ReportSheet({ report }: { report: Report }) {
  const word = FIXED[report.language];
  const made = new Date(report.made_at).toLocaleString(report.language === "hi" ? "hi-IN" : "en-IN", { dateStyle: "medium", timeStyle: "short" });
  return (
    <article className={s.sheet} lang={report.language} aria-label={report.title}>
      <header>
        <p className={s.org}>{report.organisation.name}, {report.organisation.city}</p>
        <h2>{report.title}</h2>
        <dl><div><dt>{word.for}</dt><dd>{report.patient}</dd></div><div><dt>{word.made}</dt><dd>{made}</dd></div></dl>
        {report.data === "demo" && <p className={s.demo}>{word.demo}</p>}
      </header>
      {!report.complete && <p className={s.warn}>{word.partial}</p>}
      {report.sections.map((x) => <Section key={x.id} section={x} from={report.data === "live" ? word.from : null} />)}
      <footer>
        <p>{report.safety}</p>
        <p>{word.sources}: {report.sources.length ? [...new Set(report.sources.map(sourceName))].join(", ") : "–"}</p>
      </footer>
    </article>
  );
}

function Section({ section, from }: { section: ReportSection; from: string | null }) {
  return (
    <section>
      <h3>{section.title}</h3>
      {section.message && <p className={section.state === "empty" ? s.none : s.warn}>{section.message}</p>}
      {!!section.items.length && <ul>{section.items.map((x, i) => <Item key={`${x.label}-${i}`} item={x} />)}</ul>}
      {section.notes.map((n) => <p key={n} className={s.note}>{n}</p>)}
      {from && !!section.read_from?.length && <p className={s.none}>{from}: {section.read_from.join(", ")}</p>}
    </section>
  );
}

function Item({ item }: { item: ReportItem }) {
  return (
    <li>
      <div className={s.line}><b>{item.label}</b>{item.value && <span>{item.value}</span>}
        {item.flag_text && <em data-attention={item.attention}>{item.flag_text}</em>}</div>
      {item.details.map((d) => <p key={d}>{d}</p>)}
      {item.points.length > 1 && (
        <ol className={s.points}>{item.points.map((p, i) => <li key={`${p.date}-${i}`}><b>{p.value}</b><span>{p.date}</span><span>{p.lab}</span></li>)}</ol>
      )}
    </li>
  );
}
