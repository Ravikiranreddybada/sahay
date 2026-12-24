import Link from "next/link";
import Clover from "@/components/Icons";
import { DISCLAIMER, NAV } from "@/lib/site";
import s from "./shell.module.css";

const REPO = "https://github.com/Ravikiranreddybada/sahay";
const GROUPS = [
  { title: "Platform", links: NAV[0].items! },
  { title: "Try it", links: NAV[2].items! },
  { title: "For families", links: [{ href: "/app", label: "Open Sahay" }, { href: "/login", label: "Log in" }, { href: "/signup", label: "Create an account" }] },
  { title: "Evidence", links: [{ href: "/metrics", label: "What we measured" }, { href: "/developers", label: "Developers" }, { href: REPO, label: "Source code" }] },
];

export function Footer() {
  return (
    <footer className={s.footer}>
      <div className={s.footIn}>
        <div className={s.footBrand}>
          <p className={s.footName}><Clover size={30} /> Sahay <span lang="hi">सहाय</span></p>
          <p>{DISCLAIMER}</p>
        </div>
        {GROUPS.map((g) => (
          <nav key={g.title} aria-label={g.title}>
            <h2>{g.title}</h2>
            <ul>{g.links.map((l) => <li key={l.href}><Link href={l.href} prefetch={false}>{l.label}</Link></li>)}</ul>
          </nav>
        ))}
      </div>
      <p className={s.legal}>© 2026 Sahay. A portfolio project, not a medical device. No clinical validation or certification is claimed.</p>
    </footer>
  );
}
