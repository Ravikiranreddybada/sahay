"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Assistant } from "@/components/assistant/Assistant";
import { ChatIcon, Cross } from "@/components/Icons";
import { KIND_LABEL, ORGS } from "@/lib/orgs";
import { useOrg } from "@/lib/useOrg";
import { LAUNCHER_ID, takeEarly, TRY_EVENT, type TryRequest } from "./TryButton";
import s from "./shell.module.css";

const HAS_ASSISTANT = ["/demo", "/console"];

/** The product, one press away on every page and with no login. */
export function TryPanel() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [org, setOrg] = useState(ORGS[0].id);
  const [asked, setAsked] = useState<{ n: number; question?: string }>({ n: 0 }); // a new number starts a new chat
  const opener = useRef<HTMLElement | null>(null);
  const launcher = useRef<HTMLButtonElement>(null);
  const hidden = HAS_ASSISTANT.includes(path);

  useEffect(() => { setOpen(false); }, [path]);
  useEffect(() => {
    if (hidden) return;
    const start = ({ opener: from, question }: TryRequest) => {
      opener.current = from;
      if (question) setOrg(ORGS[0].id); // the questions on the page are for the first organisation
      if (question || !open) setAsked((now) => ({ n: now.n + 1, question })); // an open chat stays, unless there is a new question
      setOpen(true);
    };
    const onTry = (e: Event) => { e.preventDefault(); start((e as CustomEvent<TryRequest>).detail); };
    window.addEventListener(TRY_EVENT, onTry);
    const early = takeEarly();
    if (early) start(early);
    return () => window.removeEventListener(TRY_EVENT, onTry);
  }, [hidden, open]);

  const close = () => {
    setOpen(false);
    requestAnimationFrame(() => (opener.current ?? launcher.current)?.focus()); // the launcher is drawn again first
  };
  if (hidden) return null;
  if (!open) {
    return (
      <button type="button" id={LAUNCHER_ID} ref={launcher} className={s.launcher} onClick={() => { opener.current = null; setAsked({ n: asked.n + 1 }); setOpen(true); }}>
        <ChatIcon size={20} /> Ask Sahay
      </button>
    );
  }
  return (
    <aside className={s.panel} role="dialog" aria-label="Try the assistant" onKeyDown={(e) => { if (e.key === "Escape") close(); }}>
      <div className={s.panelBar}>
        <label>Organisation
          <select value={org} onChange={(e) => { setOrg(e.target.value); setAsked({ n: asked.n + 1 }); }}>
            {ORGS.map((o) => <option key={o.id} value={o.id}>{o.name} ({KIND_LABEL[o.kind].toLowerCase()})</option>)}
          </select>
        </label>
        <Link href={`/demo?org=${org}`}>Full demo</Link>
        <button type="button" aria-label="Close the assistant" onClick={close}><Cross size={20} /></button>
      </div>
      <PanelChat key={`${org}-${asked.n}`} id={org} question={asked.question} />
    </aside>
  );
}

/** Mounted only while the panel is open, so a page that nobody asks does not call the API. */
function PanelChat({ id, question }: { id: string; question?: string }) {
  return <Assistant org={useOrg(id)} firstMessage={question} focusOnOpen />;
}
