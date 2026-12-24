import { Chevron } from "@/components/Icons";
import s from "./site.module.css";

/** Questions that open in place. Native disclosure: it works with the keyboard and without JavaScript. */
export function Faq({ items }: { items: { q: string; a: React.ReactNode }[] }) {
  return <div className={s.faq}>{items.map((x) => <details key={x.q} name="faq"><summary>{x.q}<Chevron size={20} /></summary><div>{x.a}</div></details>)}</div>;
}
