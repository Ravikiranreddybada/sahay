import { useEffect } from "react";
import { sourceName } from "@/lib/answer";
import { ageOn, cssText, flagged, initials, type Column, type Letterhead, type Report, type ReportItem, type ReportSection } from "@/lib/reports";
import s from "./sheet.module.css";

const FIXED = {
  en: {
    patient: "Patient", id: "Patient ID", born: "Date of birth", years: "years", sex: "Sex", number: "Report no.", made: "Made on",
    male: "Male", female: "Female", other: "Other", unknown: "Not known", missing: "Not recorded", unread: "Could not be read",
    marked: "Marked in this report", earlier: "All results", sources: "Sources", from: "Read from", demo: "Synthetic demo data",
    partial: "This report is not complete. Some records could not be shown.",
    computer: "Made by a computer from the records. It is not signed until a person signs here.",
    checked: "Checked by", reg: "Reg. no.", sign: "Signature and date", end: "End of report", page: ["Page ", " of ", ""],
  },
  hi: {
    patient: "मरीज़", id: "मरीज़ आईडी", born: "जन्म तिथि", years: "वर्ष", sex: "लिंग", number: "रिपोर्ट नं.", made: "तारीख",
    male: "पुरुष", female: "महिला", other: "अन्य", unknown: "पता नहीं", missing: "दर्ज नहीं", unread: "पढ़ा नहीं जा सका",
    marked: "इस रिपोर्ट में चिह्नित", earlier: "सभी परिणाम", sources: "स्रोत", from: "यहाँ से पढ़ा गया", demo: "नकली डेमो डेटा",
    partial: "यह रिपोर्ट पूरी नहीं है। कुछ रिकॉर्ड नहीं दिखाए जा सके।",
    computer: "यह रिकॉर्ड से कंप्यूटर ने बनाई है। किसी व्यक्ति के हस्ताक्षर के बिना यह हस्ताक्षरित नहीं मानी जाएगी।",
    checked: "जाँचकर्ता", reg: "पंजीकरण नं.", sign: "हस्ताक्षर और तारीख", end: "रिपोर्ट समाप्त", page: ["पृष्ठ ", " / ", ""],
  },
};
const SOURCES_HI: Record<string, string> = {
  "Claim records": "क्लेम रिकॉर्ड", "Appointment book": "अपॉइंटमेंट रिकॉर्ड", "Lab records": "लैब रिकॉर्ड", "Medicine records": "दवा रिकॉर्ड", "Care plan": "देखभाल योजना",
};
type Words = (typeof FIXED)["en"];
const INDIA = "Asia/Kolkata";
const NUMERIC = new Set(["result", "claimed", "approved"]);

/** One report, on the screen and on A4 paper. The identity, the number, the sources, the sign-off line and the safety note are always drawn. */
export function ReportSheet({ report, head }: { report: Report; head: Letterhead }) {
  const word = FIXED[report.language], locale = report.language === "hi" ? "hi-IN" : "en-IN";
  const made = new Date(report.made_at);
  const madeText = made.toLocaleString(locale, { dateStyle: "medium", timeStyle: "short", timeZone: INDIA });
  const demo = report.data === "demo", marks = flagged(report.sections);
  usePrintName(`${report.title} ${report.number}`);
  const onEachPage = [report.organisation.name, report.patient, report.identity.id, report.number, madeText, ...(demo ? [word.demo] : [])].join("  |  ");
  usePageRules(pageRules(onEachPage, word.page));
  return (
    <article className={s.sheet} lang={report.language} aria-label={report.title}>
      <Head report={report} head={head} />
      <div className={s.title}><h2>{report.title}</h2>{demo && <p className={s.demo}>{word.demo}</p>}</div>
      <Identity report={report} word={word} locale={locale} madeText={madeText} today={made.toLocaleDateString("en-CA", { timeZone: INDIA })} />
      <p className={s.basis}>{report.basis}</p>
      {!report.complete && <p className={s.warn}>{word.partial}</p>}
      {!!marks.length && <div className={s.marks}><b>{word.marked}</b><ul>{marks.map((m) => <li key={m}>{m}</li>)}</ul></div>}
      {report.sections.map((x) => <Section key={x.id} section={x} word={word} from={demo ? null : word.from} />)}
      <div className={s.close}>
      <div className={s.sign}>
        <p>{word.computer}</p>
        <div>
          <span className={s.rule}>{word.sign}</span>
          <p>{word.checked}: {head.signatory ? <b>{head.signatory}</b> : <i className={s.blank} />}</p>
          {head.signatory_title && <p>{head.signatory_title}</p>}
          <p>{word.reg}: {head.signatory_registration || <i className={s.blank} />}</p>
        </div>
      </div>
      <footer>
        <p>{report.safety}</p>
        <p>{word.sources}: {report.sources.length ? [...new Set(report.sources.map(sourceName))].map((x) => (report.language === "hi" && SOURCES_HI[x]) || x).join(", ") : "–"}</p>
        {head.footer && <p>{head.footer}</p>}
        <p className={s.end}>{word.end}</p>
      </footer>
      </div>
    </article>
  );
}

/** Paper size, margins, and a line on every page that says whose page it is. Browsers without page boxes leave the line out. */
function pageRules(line: string, [page, of, after]: string[]): string {
  const box = "font: 8.5pt sans-serif; color: #4a5953;";
  return `@page report { size: A4; margin: 13mm 13mm 17mm; @bottom-left { width: 82%; text-align: left; white-space: pre-wrap; content: ${cssText(line)}; ${box} }
    @bottom-right { content: ${cssText(page)} counter(page) ${cssText(of)} counter(pages) ${cssText(after)}; ${box} } }`;
}

/** The served site refuses a style element that a page adds, so the rules go in as a style sheet object. */
function usePageRules(rules: string) {
  useEffect(() => {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(rules);
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, sheet];
    return () => { document.adoptedStyleSheets = document.adoptedStyleSheets.filter((x) => x !== sheet); };
  }, [rules]);
}

/** The browser offers the page title as the file name of a PDF. */
function usePrintName(name: string) {
  useEffect(() => {
    let before = "";
    const start = () => { before = document.title; document.title = name; };
    const stop = () => { if (before) document.title = before; };
    window.addEventListener("beforeprint", start);
    window.addEventListener("afterprint", stop);
    return () => { window.removeEventListener("beforeprint", start); window.removeEventListener("afterprint", stop); };
  }, [name]);
}

function Head({ report, head }: { report: Report; head: Letterhead }) {
  const { name, city } = report.organisation;
  const contact = [head.phone, head.email, head.website].filter(Boolean);
  return (
    <header className={s.head}>
      {/* a small picture inside the page, with no address to load */}
      {head.logo ? <img src={head.logo} alt="" /> : <span className={s.mark} aria-hidden="true">{initials(name)}</span>}
      <div className={s.name}><b>{name}</b><p>{head.address || city}</p>{head.registration && <p>{head.registration}</p>}</div>
      {!!contact.length && <address>{contact.map((x) => <span key={x}>{x}</span>)}</address>}
    </header>
  );
}

function Identity({ report, word, locale, madeText, today }: { report: Report; word: Words; locale: string; madeText: string; today: string }) {
  const { id, birth_date: birth, sex, read } = report.identity;
  const none = read ? word.missing : word.unread, age = ageOn(birth, today);
  const born = age === null ? birth : `${new Date(birth).toLocaleDateString(locale, { dateStyle: "medium", timeZone: "UTC" })} (${age} ${word.years})`;
  const known: Record<string, string> = { male: word.male, female: word.female, other: word.other, unknown: word.unknown };
  const rows: [string, string][] = [[word.patient, report.patient], [word.id, id], [word.number, report.number],
    [word.born, born || none], [word.sex, known[sex] ?? (sex || none)], [word.made, madeText]];
  return <dl className={s.identity}>{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}

function Section({ section, word, from }: { section: ReportSection; word: Words; from: string | null }) {
  return (
    <section>
      <h3>{section.title}</h3>
      {section.message && <p className={section.state === "empty" ? s.none : s.warn}>{section.message}</p>}
      {!!section.items.length && (section.columns.length
        ? <Table title={section.title} columns={section.columns} items={section.items} all={word.earlier} />
        : <ol className={s.asks}>{section.items.map((x, i) => <li key={`${x.label}-${i}`}>{x.label}</li>)}</ol>)}
      {section.notes.map((n) => <p key={n} className={s.note}>{n}</p>)}
      {from && !!section.read_from?.length && <p className={s.none}>{from}: {section.read_from.join(", ")}</p>}
    </section>
  );
}

function Table({ title, columns, items, all }: { title: string; columns: Column[]; items: ReportItem[]; all: string }) {
  return (
    <table aria-label={title}>
      <thead><tr>{columns.map((c) => <th key={c.id} scope="col" data-number={NUMERIC.has(c.id) || undefined}>{c.label}</th>)}</tr></thead>
      {items.map((item, i) => (
        <tbody key={`${item.label}-${i}`}>
          <tr>{columns.map((c, n) => {
            const text = item.cells[n] || "–", marked = c.id === "status" && item.attention;
            const shared = { "data-label": c.label, "data-number": NUMERIC.has(c.id) || undefined };
            return n === 0 ? <th key={c.id} scope="row" {...shared}>{text}</th>
              : <td key={c.id} {...shared}>{marked ? <em>{text}</em> : text}</td>;
          })}</tr>
          {(item.points.length > 1 || !!item.more.length) && (
            <tr className={s.under}><td colSpan={columns.length}>
              {item.points.length > 1 && <div className={s.points}><span>{all}</span><ol>{item.points.map((p, k) => (
                <li key={`${p.date}-${k}`}><b data-flag={p.flag}>{p.value}</b> {p.date}, {p.lab}</li>))}</ol></div>}
              {item.more.map((m) => <p key={m}>{m}</p>)}
            </td></tr>)}
        </tbody>
      ))}
    </table>
  );
}
