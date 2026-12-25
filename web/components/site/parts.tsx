import Link from "next/link";
import { Arrow } from "@/components/Icons";
import { TryButton } from "./TryButton";
import s from "./site.module.css";

export const cx = (...names: (string | false | undefined)[]) => names.filter(Boolean).join(" ");

export function Action({ href, children, quiet }: { href: string; children: React.ReactNode; quiet?: boolean }) {
  return <Link href={href} className={quiet ? s.quiet : s.action}>{children}{!quiet && <Arrow size={18} />}</Link>;
}

export function PageHead({ title, children, actions }: { title: string; children: React.ReactNode; actions?: React.ReactNode }) {
  return (
    <div className={s.pageHead}>
      <h1>{title}</h1>
      <div><p>{children}</p>{actions && <div className={s.actions}>{actions}</div>}</div>
    </div>
  );
}

export type Tint = "mint" | "butter" | "blush" | "peach";

export function Section({ id, title, lead, children, tint }: { id: string; title: string; lead?: string; children: React.ReactNode; tint?: Tint | boolean }) {
  return (
    <section className={cx(s.section, tint && s.tint)} data-tint={tint === true ? "mint" : tint || undefined} aria-labelledby={id} data-reveal>
      <div className={s.in}>
        <div className={s.sectionHead}><h2 id={id}>{title}</h2>{lead && <p>{lead}</p>}</div>
        {children}
      </div>
    </section>
  );
}

export function Closing({ title = "Ask it something", text = "Choose an organisation and type a question. There is no login.", link = { href: "/demos", label: "See the six tasks" } }: { title?: string; text?: string; link?: { href: string; label: string } }) {
  return (
    <section className={s.closing} aria-labelledby="closing">
      <div className={s.in}>
        <div><h2 id="closing">{title}</h2><p>{text}</p></div>
        <div className={s.actions}><TryButton className={s.action}>Try product <Arrow size={18} /></TryButton><Action href={link.href} quiet>{link.label}</Action></div>
      </div>
    </section>
  );
}

/** Label and text in two columns, for lists that would otherwise become a grid of equal cards. */
export function Rows({ items }: { items: { title: string; text: React.ReactNode; side?: React.ReactNode }[] }) {
  return (
    <dl className={s.rows}>
      {items.map((x) => <div key={x.title}><dt>{x.title}</dt><dd>{x.text}</dd>{x.side && <dd className={s.side}>{x.side}</dd>}</div>)}
    </dl>
  );
}

export const State = ({ value }: { value: string }) => <span className={s.state} data-state={value.toLowerCase()}>{value}</span>;
