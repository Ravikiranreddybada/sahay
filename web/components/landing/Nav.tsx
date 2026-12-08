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

const LOGIN = "/login";
const SIGNUP = "/signup";

export default function Nav() {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState("#top");

  // Highlight the link for the section in view, not always "Home".
  useEffect(() => {
    const sections = LINKS.map((l) => document.querySelector(l.href)).filter((el): el is Element => !!el);
    const io = new IntersectionObserver(
      (entries) => {
        const hit = entries.filter((e) => e.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
        if (hit) setActive(`#${hit.target.id}`);
      },
      { rootMargin: "-40% 0px -50% 0px", threshold: [0, 0.25, 0.5] },
    );
    sections.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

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
          {LINKS.map((l) => (
            <li key={l.href}>
              <a href={l.href} className={s.navLink} aria-current={active === l.href ? "location" : undefined}>
                {l.label}
              </a>
            </li>
          ))}
        </ul>
        <div className={s.navCtas}>
          <a href={SIGNUP} className={`${s.pill} ${s.pillOlive} ${s.navSignup}`}>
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
        <a href={SIGNUP} className={`${s.pill} ${s.pillOlive}`}>
          Sign up <Arrow className={s.pillIcon} />
        </a>
        <a href={LOGIN} className={`${s.pill} ${s.pillOrange}`}>
          Log in <Person className={s.pillIcon} />
        </a>
      </div>
    </header>
  );
}
