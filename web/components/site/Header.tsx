"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import Clover, { Chevron } from "@/components/Icons";
import { NAV } from "@/lib/site";
import { TryButton } from "./TryButton";
import s from "./shell.module.css";

export function Header() {
  const path = usePathname();
  const [group, setGroup] = useState<string | null>(null);
  const [menu, setMenu] = useState(false);
  const root = useRef<HTMLElement>(null);

  useEffect(() => { setGroup(null); setMenu(false); }, [path]);
  useEffect(() => {
    if (!group && !menu) return;
    const close = () => { setGroup(null); setMenu(false); };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      root.current?.querySelector<HTMLElement>('button[aria-expanded="true"]')?.focus();
      close();
    };
    const onPress = (e: PointerEvent) => { if (!root.current?.contains(e.target as Node)) close(); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onPress);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("pointerdown", onPress); };
  }, [group, menu]);

  const here = (href: string) => (path === href ? "page" as const : undefined);
  return (
    <header className={s.header} ref={root}>
      <div className={s.bar}>
        <Link href="/" className={s.logo} aria-label="Sahay home"><Clover size={28} /><span>Sahay</span></Link>
        <nav className={s.nav} aria-label="Main">
          <ul>
            {NAV.map((n) => (
              <li key={n.label}>
                {n.items ? (
                  <>
                    <button type="button" aria-expanded={group === n.label} aria-controls={`menu-${n.label}`}
                      onClick={() => setGroup(group === n.label ? null : n.label)}>{n.label} <Chevron size={16} /></button>
                    <ul id={`menu-${n.label}`} className={s.drop} hidden={group !== n.label}>
                      {n.items.map((l) => (
                        <li key={l.href}><Link href={l.href} aria-current={here(l.href)}><b>{l.label}</b><span>{l.note}</span></Link></li>
                      ))}
                    </ul>
                  </>
                ) : <Link href={n.href} aria-current={here(n.href)}>{n.label}</Link>}
              </li>
            ))}
          </ul>
        </nav>
        <div className={s.actions}>
          <Link href="/login" className={s.login}>Log in</Link>
          <TryButton className={s.try}>Try product</TryButton>
          <button type="button" className={s.menuBtn} aria-expanded={menu} aria-controls="site-menu" onClick={() => setMenu(!menu)}>
            {menu ? "Close menu" : "Open menu"}
          </button>
        </div>
      </div>
      <nav id="site-menu" className={s.menu} hidden={!menu} aria-label="All pages">
        <ul>
          {NAV.flatMap((n) => n.items ?? [n]).map((l) => <li key={l.href}><Link href={l.href} aria-current={here(l.href)} onClick={() => setMenu(false)}>{l.label}</Link></li>)}
          <li><Link href="/login">Log in</Link></li>
          <li><Link href="/signup">Create a family account</Link></li>
        </ul>
      </nav>
    </header>
  );
}
