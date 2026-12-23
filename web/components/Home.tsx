"use client";
import { useEffect, useRef, useState } from "react";
import { Channels } from "@/components/Channels";
import { Chat, forgetChat } from "@/components/Chat";
import { Evals } from "@/components/Evals";
import { Health } from "@/components/Health";
import { Activity, Book, ChatIcon, Cross, Gauge, Heart, Menu, Phone } from "@/components/Icons";
import { Knowledge } from "@/components/Knowledge";
import { OpsAccess } from "@/components/OpsAccess";
import Clover from "@/components/landing/Clover";
import { Traces } from "@/components/Traces";
import { PERSONAS, initials, persona } from "@/lib/personas";
import { choosePersona, getAccount, getPersonaChoice, signOutLocal, type Account } from "@/lib/account";
import { forgetSessions, getJSON, opsRole } from "@/lib/api";
import { handleTabKey } from "@/lib/tabKeys";
import { localeLabels, messages, type Locale } from "@/lib/i18n";

const AREAS = {
  patient: { label: "Patient", tabs: ["Chat", "Health", "WhatsApp"] },
  office: { label: "Operations", tabs: ["Traces", "Evals", "Knowledge"] },
} as const;
const TAB_ICON: Record<string, (p: { size?: number }) => React.ReactElement> = {
  Chat: ChatIcon, Health: Heart, WhatsApp: Phone, Traces: Activity, Evals: Gauge, Knowledge: Book,
};
type Area = keyof typeof AREAS;
type Meta = { mode: string; models: { fast: string; smart: string }; prompt_version: string; kb_version: string; tools: string[]; storage?: { checkpoints: string; cache: string } };
type Session = { authenticated: false } | { authenticated: true; sub: string; role: "member" | "ops" };
const demoAuthEnabled = process.env.NEXT_PUBLIC_DEMO_AUTH === "true"
  || (process.env.NODE_ENV !== "production" && process.env.NEXT_PUBLIC_DEMO_AUTH !== "false");

export default function Home() {
  const [area, setArea] = useState<Area>("patient");
  // Small screens: the sidebar becomes a drawer opened from the round menu button.
  const [navOpen, setNavOpen] = useState(false);
  const navTrigger = useRef<HTMLButtonElement>(null);
  const closeNavButton = useRef<HTMLButtonElement>(null);
  const [chatRevision, setChatRevision] = useState(0);
  const [locale, setLocale] = useState<Locale>("en");
  const [connection, setConnection] = useState<"offline" | "reconnected" | null>(null);
  const copy = messages[locale];
  const [tab, setTab] = useState<Record<Area, string>>({ patient: "Chat", office: "Traces" });
  const [user, setUser] = useState<string>(PERSONAS[0].id);
  const [meta, setMeta] = useState<Meta | null | undefined>(undefined);
  const [session, setSession] = useState<Session | undefined>(demoAuthEnabled ? { authenticated: true, sub: user, role: "ops" } : undefined);
  const [demoReady, setDemoReady] = useState(!demoAuthEnabled);
  const [account, setAccount] = useState<Account | null>(null);
  const [role, setRole] = useState<"ops" | "viewer" | null>(null);
  useEffect(() => {
    if (!navOpen) return;
    closeNavButton.current?.focus();
    const desktop = window.matchMedia("(min-width: 861px)");
    const resize = (event: MediaQueryListEvent) => { if (event.matches) setNavOpen(false); };
    desktop.addEventListener("change", resize);
    return () => desktop.removeEventListener("change", resize);
  }, [navOpen]);
  function openNav(trigger: HTMLButtonElement) {
    navTrigger.current = trigger;
    setNavOpen(true);
  }
  function closeNav() {
    setNavOpen(false);
    requestAnimationFrame(() => {
      const trigger = navTrigger.current;
      const menu = trigger?.getClientRects().length ? trigger : document.querySelector<HTMLButtonElement>(".mobile-bar button, .keep:not([hidden]) .nav-menu");
      menu?.focus();
    });
  }
  // Demo builds: pick up who signed in on /login or /signup (kept in this browser).
  useEffect(() => {
    if (!demoAuthEnabled) return;
    const a = getAccount();
    const choice = getPersonaChoice();
    setAccount(a);
    if (a) setUser(a.sub);
    else if (choice === "ops") setArea("office");
    else if (choice && PERSONAS.some((p) => p.id === choice)) setUser(choice);
    setDemoReady(true);
  }, []);
  function pickUser(id: string) {
    setUser(id);
    choosePersona(id);
  }
  function pickArea(a: Area) {
    setArea(a);
    if (demoAuthEnabled) choosePersona(a === "office" ? "ops" : user);
  }
  function demoSignOut() {
    forgetChat(user);
    signOutLocal();
    forgetSessions();
    window.location.assign("/");
  }
  useEffect(() => {
    if (!demoReady || account || (!demoAuthEnabled && !(session?.authenticated && session.role === "ops"))) {
      setMeta(null);
      return;
    }
    getJSON<Meta>("v1/meta", "ops").then(setMeta).catch(() => setMeta(null));
    if (demoAuthEnabled) opsRole().then(setRole).catch(() => setRole(null));
  }, [session, account, demoReady]);
  useEffect(() => {
    const offline = () => setConnection("offline");
    const online = () => {
      setConnection("reconnected");
      window.setTimeout(() => setConnection((current) => current === "reconnected" ? null : current), 4000);
    };
    if (!navigator.onLine) offline();
    window.addEventListener("offline", offline);
    window.addEventListener("online", online);
    return () => {
      window.removeEventListener("offline", offline);
      window.removeEventListener("online", online);
    };
  }, []);
  useEffect(() => {
    if (demoAuthEnabled) return;
    fetch("/auth/session", { cache: "no-store", credentials: "same-origin" })
      .then((response) => response.ok ? response.json() as Promise<Session> : { authenticated: false } as Session)
      .then(setSession)
      .catch(() => setSession({ authenticated: false }));
  }, []);
  useEffect(() => {
    if (!demoAuthEnabled && session?.authenticated) setArea(session.role === "ops" ? "office" : "patient");
  }, [session]);
  const demoPersona = demoAuthEnabled && demoReady && !account;
  const availableAreas: Area[] = demoPersona ? ["patient", "office"]
    : !demoAuthEnabled && session?.authenticated && session.role === "ops" ? ["office"] : ["patient"];
  const current = tab[area];
  const authenticated = demoReady && (demoAuthEnabled || session?.authenticated === true);
  const activeUser = demoAuthEnabled ? user : session?.authenticated ? session.sub : "";

  async function signOut() {
    const response = await fetch("/auth/logout", { method: "POST", credentials: "same-origin" });
    if (response.ok) forgetChat(activeUser);
    const result = await response.json() as { logout_url?: string | null };
    window.location.assign(result.logout_url || "/");
  }

  return (
    <div className={`app area-${area}${navOpen ? " nav-open" : ""}`} lang={locale === "hinglish" ? "hi-Latn" : locale}>
      <aside id="sahay-sidebar" className="side" aria-label="Sahay" onKeyDown={(event) => { if (navOpen && event.key === "Escape") closeNav(); }}>
        <div className="brand">
          <a href="/" className="brand-home" aria-label="Sahay home">
            <span className="brand-mark"><Clover size={24} /></span>
            <span className="brand-name">Sahay</span>
            <span className="brand-deva" lang="hi">सहाय</span>
          </a>
          <label className="locale-picker">
            <span className="sr-only">{copy.app.language}</span>
            <select aria-label={copy.app.language} value={locale} onChange={(event) => setLocale(event.target.value as Locale)}>
              {Object.entries(localeLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <button ref={closeNavButton} type="button" className="round side-close" onClick={closeNav} aria-label={copy.app.closeMenu}><Cross size={16} /></button>
        </div>
        <div className="areas" role="tablist" aria-label={copy.app.area} onKeyDown={(event) => handleTabKey(event, (index) => pickArea(availableAreas[index]))}>
          {availableAreas.map((a) => (
            <button key={a} role="tab" aria-selected={area === a} tabIndex={area === a ? 0 : -1} className="area" disabled={!authenticated} onClick={() => pickArea(a)}>{a === "patient" ? copy.app.patient : copy.app.operations}</button>
          ))}
        </div>
        <nav className="nav" role="tablist" aria-label={area === "patient" ? copy.app.patient : copy.app.operations}
          onKeyDown={(event) => handleTabKey(event, (index) => setTab({ ...tab, [area]: AREAS[area].tabs[index] }))}>
          {AREAS[area].tabs.map((t) => {
            const Icon = TAB_ICON[t];
            return (
              <button key={t} role="tab" className="nav-item" aria-selected={current === t} tabIndex={current === t ? 0 : -1} disabled={!authenticated} onClick={() => { setTab({ ...tab, [area]: t }); if (navOpen) closeNav(); }}>
                <Icon size={17} />{copy.app[t.toLowerCase() as keyof typeof copy.app]}
              </button>
            );
          })}
        </nav>
        <div className="side-foot">
          {/* Model names, tool counts and backend state are for the operations team only. */}
          {area === "office" && <div className="engine-card" title={meta ? `kb ${meta.kb_version}${meta.storage ? ` · ${meta.storage.checkpoints} · ${meta.storage.cache}` : ""}` : undefined}>
            <span className="label">{copy.app.engine}</span>
            <div className="engine">
              {meta === undefined ? "Connecting…" : meta === null ? <b className="engine-down">Backend offline</b> : (
                <>
                  <span className={`engine-dot${meta.mode === "offline" ? " off" : ""}`} />
                  <span>{meta.mode === "offline" ? "Offline engine" : `${meta.models.fast} / ${meta.models.smart}`}</span>
                  <span className="engine-sep">{meta.tools.length} tools</span>
                </>
              )}
            </div>
          </div>}
          <div className="me">
            {demoAuthEnabled && <span className="avatar" aria-hidden>{area === "patient" ? initials(account?.name ?? persona(user).name) : "OP"}</span>}
            {!demoAuthEnabled ? (
              session?.authenticated ? <div className="who">
                <span className="label">{copy.app.signedInSecurely}</span><span className="who-ops">{session.role === "ops" ? copy.app.operations : copy.app.member}</span>
                <button type="button" className="signout" onClick={signOut}>{copy.app.signOut}</button>
              </div> : <a className="who" href="/auth/login?next=/app">
                <span className="label">{copy.app.secureAccess}</span><span className="who-ops">{session === undefined ? copy.app.checking : copy.app.signIn}</span>
              </a>
            ) : account ? (
              <div className="who">
                <span className="label">{copy.app.signedInAs}</span><span className="who-ops">{account.name}</span>
                <button type="button" className="signout" onClick={demoSignOut}>{copy.app.signOut}</button>
              </div>
            ) : area === "patient" ? (
              <div className="who">
                <label className="who-pick">
                  <span className="label">{copy.app.signedInAs}</span>
                  <select value={user} onChange={(e) => pickUser(e.target.value)} aria-label={copy.app.signedInAs}>
                    <optgroup label={copy.app.demoFamilies}>
                      {PERSONAS.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.id}</option>)}
                    </optgroup>
                  </select>
                </label>
                <button type="button" className="signout" onClick={demoSignOut}>{copy.app.signOut}</button>
              </div>
            ) : <div className="who"><span className="label">{copy.app.signedInAs}</span><span className="who-ops">Operations</span>
                <button type="button" className="signout" onClick={demoSignOut}>{copy.app.signOut}</button></div>}
          </div>
        </div>
      </aside>
      {navOpen && <button className="side-scrim" tabIndex={-1} aria-hidden="true" onClick={closeNav} />}
      <main className="main" inert={navOpen}>
        {current !== "Chat" && <div className="mobile-bar">
          <button type="button" className="round" onClick={(event) => openNav(event.currentTarget)} aria-label={copy.chat.menu} aria-controls="sahay-sidebar" aria-expanded={navOpen}><Menu size={19} /></button>
          <span className="mobile-title">{copy.app[current.toLowerCase() as keyof typeof copy.app]}</span>
        </div>}
        {connection && <div className="connection-banner" role="status" aria-live="polite">{connection === "offline" ? copy.app.offline : copy.app.reconnected}</div>}
        {!authenticated ? <section className="page"><div className="closed"><h2>{(!demoReady || session === undefined) ? copy.app.checkingSession : copy.app.signInPrompt}</h2>{demoReady && session !== undefined && <p><a className="btn primary" href="/auth/login?next=/app">{copy.app.signIn}</a></p>}</div></section> : <>
          {/* Chat stays mounted so a conversation survives a look at Health or Operations. */}
          <div className="keep" hidden={current !== "Chat"}><Chat key={`${activeUser}:${chatRevision}`} user={activeUser} demo={demoPersona} locale={locale} copy={copy} onMenu={openNav} onHealth={() => setTab({ ...tab, [area]: "Health" })} navOpen={navOpen} /></div>
          {area === "office" && role === "viewer" && <OpsAccess onUnlocked={() => setRole("ops")} />}
          {current === "Health" && <Health key={activeUser} user={activeUser} demo={demoPersona} localAccount={!!account} copy={copy} onHistoryErased={() => { forgetChat(activeUser); setChatRevision((n) => n + 1); }} />}
          {current === "WhatsApp" && (demoPersona ? <Channels key={activeUser} user={activeUser} /> : <div className="page"><div className="page-head">
            <h2>{copy.app.whatsapp}</h2><p className="sub">{copy.app.whatsappUnavailable}</p>
          </div></div>)}
          {current === "Traces" && <Traces key={role} readOnly={role === "viewer"} />}
          {current === "Evals" && <Evals />}
          {current === "Knowledge" && <Knowledge key={role} readOnly={role === "viewer"} />}
        </>}
      </main>
    </div>
  );
}
