import type { Metadata } from "next";
import Link from "next/link";
import { PageHead } from "@/components/site/parts";
import s from "@/components/site/site.module.css";
import { METRICS } from "@/lib/metrics";

export const metadata: Metadata = { title: "Measured results · Sahay" };

const SOURCE_ROOT = "https://github.com/Ravikiranreddybada/sahay/blob/main";

export default function Page() {
  return (
    <>
      <PageHead title="What we measured">Only values we ran ourselves, each with its date and where it is recorded. What was not measured is said so.</PageHead>
      <div className={`${s.in} ${s.results}`}>
        {METRICS.map((group) => (
          <section key={group.title} aria-label={group.title}>
            <div><h2>{group.title}</h2><p>{group.note}</p></div>
            <ul>
              {group.rows.map((m) => (
                <li key={m.what}>
                  <b>{m.value}</b>
                  <div><h3>{m.what}</h3><p>{m.setup}</p><p>{m.date} · <a href={`${SOURCE_ROOT}/${m.source}`} aria-label={`Source for ${m.what.toLowerCase()}`}>Source</a></p></div>
                </li>
              ))}
            </ul>
          </section>
        ))}
        <p className={s.back}><Link href="/" className={s.quiet}>Back to Sahay</Link></p>
      </div>
    </>
  );
}
