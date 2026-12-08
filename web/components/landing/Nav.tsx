"use client";

import { useEffect, useState } from "react";
import Clover, { Arrow, Person } from "./Clover";
import s from "./landing.module.css";

const LINKS = [
  { href: "#top", label: "Home" },
  { href: "#assistant", label: "Assistant" },
  { href: "#checkup", label: "Check-up" },
  { href: "#app", label: "App" },
  { href: "#safety", label: "Safety" },
];

const LOGIN = "/auth/login?next=/app";

export default function Nav() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <header className={s.nav} data-scrolled={scrolled || undefined} data-open={open || undefined}>
      <nav className={s.navInner} aria-label="Main">
        <a href="#top" className={s.badge} aria-label="Sahay, back to top">
          <Clover size={46} />
        </a>
        <ul className={s.navLinks}>
          {LINKS.map((l, i) => (
            <li key={l.href}>
              <a href={l.href} className={s.navLink} aria-current={i === 0 ? "page" : undefined}>
                {l.label}
              </a>
            </li>
          ))}
        </ul>
        <div className={s.navCtas}>
          <a href={LOGIN} className={`${s.pill} ${s.pillOlive} ${s.navSignup}`}>
            Sign up <Arrow className={s.pillIcon} />
          </a>
          <a href={LOGIN} className={`${s.pill} ${s.pillOrange}`}>
            Log in <Person className={s.pillIcon} />
          </a>
          <button
            type="button"
            className={s.menuBtn}
            aria-expanded={open}
            aria-controls="landing-menu"
            onClick={() => setOpen((v) => !v)}
          >
            <span className={s.srOnly}>{open ? "Close menu" : "Open menu"}</span>
            <span className={s.menuBars} aria-hidden="true" />
          </button>
        </div>
      </nav>
      <div id="landing-menu" className={s.menu} hidden={!open}>
        <ul>
          {LINKS.map((l) => (
            <li key={l.href}>
              <a href={l.href} onClick={() => setOpen(false)}>
                {l.label}
              </a>
            </li>
          ))}
        </ul>
        <a href={LOGIN} className={`${s.pill} ${s.pillOlive}`}>
          Sign up <Arrow className={s.pillIcon} />
        </a>
      </div>
    </header>
  );
}
