import Link from "next/link";
import { stopIn, walkFor } from "@/lib/walk";
import s from "./walk.module.css";

/** The guided path through one organisation. It is part of the page, so the visitor can leave it at any time. */
export function Walk({ org, at }: { org: string; at?: string }) {
  const stops = walkFor(org), now = stopIn(at, stops);
  if (now === null) return null;
  const here = stops[now - 1], next = stops[now];
  return (
    <nav className={s.walk} aria-label="Guided demo">
      <ol>{stops.map((x, i) => <li key={x.title}><Link href={x.href} aria-current={i + 1 === now ? "step" : undefined}>{i + 1}. {x.title}</Link></li>)}</ol>
      <p>{here.look}</p>
      {next ? <Link className={s.next} href={next.href}>Next: {next.title.toLowerCase()}</Link> : <Link className={s.next} href="/demo">Choose another organisation</Link>}
    </nav>
  );
}
