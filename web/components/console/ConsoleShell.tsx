"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import Clover, { type Check } from "@/components/Icons";
import { Pill } from "@/components/ui/Motion";
import type { Org } from "@/lib/orgs";
import { said } from "@/lib/workspace";
import { useLoad } from "./useLoad";
import s from "./console.module.css";

export type NavGroup<V extends string> = { title: string; items: { id: V; label: string; icon: typeof Check }[] };
type Message = { bad: boolean; text: string } | null;

/** The organisation of this console, and one way to change it that always says what happened. */
export function useOrgChange(as: string, start: Org) {
  const loaded = useLoad<Org>("v1/org", as);
  const [org, setOrg] = useState<Org>(start);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message>(null);
  useEffect(() => { if (loaded.data) setOrg(loaded.data); }, [loaded.data]);

  async function change(work: () => Promise<Org>, done: string): Promise<boolean> {
    setBusy(true);
    setMessage(null);
    try {
      const next = await work();
      setOrg((now) => ({ ...now, ...next })); // the answer to a change does not repeat the role
      setMessage({ bad: false, text: done });
      return true;
    } catch (e) {
      setMessage({ bad: true, text: said(e) });
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { org, busy, message, change, clear: () => setMessage(null), ready: !!loaded.data, error: loaded.error, reload: loaded.reload };
}

type Props<V extends string> = {
  state: ReturnType<typeof useOrgChange>; groups: NavGroup<V>[]; view: V; open: (view: V) => void; title: [string, string]; waiting: string;
  top: React.ReactNode; foot: React.ReactNode; banner?: React.ReactNode; action?: React.ReactNode; children: React.ReactNode;
};

/** The frame that the demo console and the workspace of a live client share. */
export function ConsoleShell<V extends string>({ state, groups, view, open, title, waiting, top, foot, banner, action, children }: Props<V>) {
  const { org, message, ready, error, reload } = state;
  const menu = useRef<HTMLElement>(null);
  useEffect(() => { // on a phone the menu is one row that scrolls: keep the open page in sight, and do not move the page itself
    const row = menu.current, item = row?.querySelector("[aria-current]");
    if (!row || !item) return;
    const [r, i] = [row.getBoundingClientRect(), item.getBoundingClientRect()];
    if (i.left < r.left || i.right > r.right) row.scrollBy({ left: i.left - r.left - (r.width - i.width) / 2 });
  }, [view]);
  return (
    <div className={s.root} style={{ "--org": org.accent_hex } as React.CSSProperties}>
      <a href="#console-main" className={s.skip}>Skip to content</a>
      <aside className={s.side}>
        <Link href="/" className={s.logo} aria-label="Sahay home"><Clover size={24} /> Sahay <span>console</span></Link>
        {top}
        <nav aria-label="Console" ref={menu}>
          {groups.map((g) => (
            <div key={g.title}><h2>{g.title}</h2>
              <ul>{g.items.map(({ id, label, icon: Icon }) => <li key={id}><button type="button" aria-current={view === id ? "page" : undefined} onClick={() => open(id)}>{view === id && <Pill id="console-nav" />}<Icon size={18} /> {label}</button></li>)}</ul></div>
          ))}
        </nav>
        {foot}
      </aside>
      <main id="console-main" className={s.main}>
        {banner}
        <header><div><h1>{title[0]}</h1><p>{title[1]}</p></div>{action}</header>
        {error && <p className={s.error} role="alert">{error} <button type="button" onClick={reload}>Try again</button></p>}
        <p role="status" className={message ? (message.bad ? s.error : s.saved) : "sr-only"}>{message?.text ?? (ready ? "" : "Opening the workspace")}</p>
        {!ready && !error && <p className={s.muted}>{waiting}</p>}
        {ready && children}
      </main>
    </div>
  );
}
