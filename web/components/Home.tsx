"use client";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { Channels } from "@/components/Channels";
import { Chat, forgetChat, type Ask } from "@/components/Chat";
import { Evals } from "@/components/Evals";
import { Health } from "@/components/Health";
import Clover, { Activity, Book, ChatIcon, Cross, Gauge, Heart, Menu, Phone, Plus, Send } from "@/components/Icons";
import { Knowledge } from "@/components/Knowledge";
import { MessageDesk } from "@/components/MessageDesk";
import { OpsAccess } from "@/components/OpsAccess";
import { Traces } from "@/components/Traces";
import { CommandMenu, type ChoiceGroup } from "@/components/ui/CommandMenu";
import { Pill } from "@/components/ui/Motion";
import { PERSONAS, initials, persona } from "@/lib/personas";
import { choosePersona, getAccount, getPersonaChoice, signOutLocal, type Account } from "@/lib/account";
import { forgetSessions, getJSON, opsRole } from "@/lib/api";
import { handleTabKey } from "@/lib/tabKeys";
import { localeLabels, localizedExample, messages, type Locale } from "@/lib/i18n";
import { suggestionsFor } from "@/lib/suggestions";
import { readParam, writeParam } from "@/lib/urlState";

const AREAS = {
  patient: { label: "Patient", tabs: ["Chat", "Health", "WhatsApp"] },
  office: { label: "Operations", tabs: ["Traces", "Evals", "Knowledge", "Messages"] },
} as const;
const TAB_ICON: Record<string, (p: { size?: number }) => React.ReactElement> = {
  Chat: ChatIcon, Health: Heart, WhatsApp: Phone, Traces: Activity, Evals: Gauge, Knowledge: Book, Messages: Send,
};
type Area = keyof typeof AREAS;
type Place = { area: Area; tab: string };
const VIEW = "view", LOCALE_KEY = "sahay.locale";
type Meta = { mode: string; models: { fast: string; smart: string }; prompt_version: string; kb_version: string; tools: string[]; storage?: { checkpoints: string; cache: string } };
type Session = { authenticated: false } | { authenticated: true; sub: string; role: "member" | "ops" };
const demoAuthEnabled = process.env.NEXT_PUBLIC_DEMO_AUTH === "true"
  || (process.env.NODE_ENV !== "production" && process.env.NEXT_PUBLIC_DEMO_AUTH !== "false");

/** The place that ?view= names, when this account may open it. */
function placeInAddress(allowed: Area[]): Place | null {
  const view = readParam(VIEW);
  for (const area of allowed) {
    const tab = AREAS[area].tabs.find((t) => t.toLowerCase() === view);
    if (tab) return { area, tab };
  }
  return null;
}

export default function Home() {
  const [area, setArea] = useState<Area>("patient");
  // Small screens: the sidebar becomes a drawer opened from the round menu button.
  const [navOpen, setNavOpen] = useState(false);
  const navTrigger = useRef<HTMLButtonElement>(null);
  /** What the plain address opens: Chat, or Traces for the operations team. */
  const start = useRef<Place>({ area: "patient", tab: "Chat" });
  const [ask, setAsk] = useState<Ask | null>(null);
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
    else if (choice === "ops") { start.current = { area: "office", tab: "Traces" }; setArea("office"); }
    else if (choice && PERSONAS.some((p) => p.id === choice)) setUser(choice);
    showPlace(placeInAddress(a ? ["patient"] : ["patient", "office"]));
    setDemoReady(true);
  }, []);
  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(LOCALE_KEY);
      if (saved && saved in messages) setLocale(saved as Locale);
    } catch {
      // A browser without storage starts in English.
    }
  }, []);
  function pickLocale(next: Locale) {
    setLocale(next);
    try { window.localStorage.setItem(LOCALE_KEY, next); } catch { /* the choice then lasts for this visit */ }
  }
  function showPlace(place: Place | null) {
    if (!place) return;
    setArea(place.area);
    setTab((now) => ({ ...now, [place.area]: place.tab }));
  }
  /** Opens a tab because the person asked for it, and puts it in the address. */
  function go(place: Place, keepMenu = false) {
    showPlace(place);
    const plain = place.area === start.current.area && place.tab === start.current.tab;
    writeParam(VIEW, plain ? null : place.tab.toLowerCase());
    if (demoAuthEnabled && !account && place.area !== area) choosePersona(place.area === "office" ? "ops" : user);
    if (navOpen && !keepMenu) closeNav();
  }
  function newChat() {
    forgetChat(activeUser);
    setAsk(null);
    setChatRevision((n) => n + 1);
    go({ area: "patient", tab: "Chat" });
  }
  function askInChat(text: string) {
    go({ area: "patient", tab: "Chat" });
    setAsk((last) => ({ id: (last?.id ?? 0) + 1, text }));
  }
  function pickUser(id: string) {
    setUser(id);
    choosePersona(id);
  }
  const pickArea = (a: Area) => { if (a !== area) go({ area: a, tab: tab[a] }, true); };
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
    if (demoAuthEnabled || !session?.authenticated) return;
    const own: Area = session.role === "ops" ? "office" : "patient";
    start.current = { area: own, tab: AREAS[own].tabs[0] };
    showPlace(placeInAddress([own]) ?? start.current);
  }, [session]);
  const demoPersona = demoAuthEnabled && demoReady && !account;
  const availableAreas: Area[] = demoPersona ? ["patient", "office"]
    : !demoAuthEnabled && session?.authenticated && session.role === "ops" ? ["office"] : ["patient"];
  const onBack = useEffectEvent(() => showPlace(placeInAddress(availableAreas) ?? start.current));
  useEffect(() => {
    const back = () => onBack();
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, []);
  const current = tab[area];
  const authenticated = demoReady && (demoAuthEnabled || session?.authenticated === true);
  const activeUser = demoAuthEnabled ? user : session?.authenticated ? session.sub : "";

  async function signOut() {
    const response = await fetch("/auth/logout", { method: "POST", credentials: "same-origin" });
    if (response.ok) forgetChat(activeUser);
    const result = await response.json() as { logout_url?: string | null };
    window.location.assign(result.logout_url || "/");
  }

  const label = (t: string) => copy.app[t.toLowerCase() as keyof typeof copy.app];
  const choices: ChoiceGroup[] = [
    { heading: copy.app.goTo, items: availableAreas.flatMap((a) => AREAS[a].tabs.map((t) => {
      const Icon = TAB_ICON[t];
      return { id: `go-${t}`, label: label(t), hint: a === "patient" ? copy.app.patient : copy.app.operations, icon: <Icon size={18} />, run: () => go({ area: a, tab: t }) };
    })) },
    ...(availableAreas.includes("patient") ? [{ heading: copy.app.actions, items: [{ id: "new-chat", label: copy.chat.newChat, icon: <Plus size={18} />, run: newChat }] }] : []),
    ...(demoPersona ? suggestionsFor(user).map((g) => ({ heading: localizedExample(g.group, copy), items: g.items.map((x) => (
      { id: x.q, label: x.q, hint: localizedExample(x.label, copy), icon: <ChatIcon size={18} />, run: () => askInChat(x.q) })) })) : []),
  ];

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
            <select aria-label={copy.app.language} value={locale} onChange={(event) => pickLocale(event.target.value as Locale)}>
              {Object.entries(localeLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <button ref={closeNavButton} type="button" className="round side-close" onClick={closeNav} aria-label={copy.app.closeMenu}><Cross size={16} /></button>
        </div>
        {authenticated && <CommandMenu groups={choices} words={{ open: copy.app.search, placeholder: copy.app.searchPlaceholder, empty: copy.app.searchEmpty }} />}
        {availableAreas.length > 1 && <div className="areas" role="tablist" aria-label={copy.app.area} onKeyDown={(event) => handleTabKey(event, (index) => pickArea(availableAreas[index]))}>
          {availableAreas.map((a) => (
            <button key={a} role="tab" aria-selected={area === a} tabIndex={area === a ? 0 : -1} className="area" disabled={!authenticated} onClick={() => pickArea(a)}>{area === a && <Pill id="area" />}{a === "patient" ? copy.app.patient : copy.app.operations}</button>
          ))}
        </div>}
        <nav className="nav" role="tablist" aria-label={area === "patient" ? copy.app.patient : copy.app.operations}
          onKeyDown={(event) => handleTabKey(event, (index) => go({ area, tab: AREAS[area].tabs[index] }))}>
          {AREAS[area].tabs.map((t) => {
            const Icon = TAB_ICON[t];
            return (
              <button key={t} role="tab" className="nav-item" aria-selected={current === t} tabIndex={current === t ? 0 : -1} disabled={!authenticated} onClick={() => go({ area, tab: t })}>
                {current === t && <Pill id="nav" />}<Icon size={18} />{label(t)}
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
          <span className="mobile-title">{label(current)}</span>
        </div>}
        {connection && <div className="connection-banner" role="status" aria-live="polite">{connection === "offline" ? copy.app.offline : copy.app.reconnected}</div>}
        {!authenticated ? <section className="page"><div className="closed"><h2>{(!demoReady || session === undefined) ? copy.app.checkingSession : copy.app.signInPrompt}</h2>{demoReady && session !== undefined && <p><a className="btn primary" href="/auth/login?next=/app">{copy.app.signIn}</a></p>}</div></section> : <>
          {/* Chat stays mounted so a conversation survives a look at Health or Operations. */}
          <div className="keep" hidden={current !== "Chat"}><Chat key={`${activeUser}:${chatRevision}`} user={activeUser} demo={demoPersona} locale={locale} copy={copy} onMenu={openNav} onHealth={() => go({ area: "patient", tab: "Health" })} navOpen={navOpen} ask={ask} /></div>
          {area === "office" && role === "viewer" && <OpsAccess onUnlocked={() => setRole("ops")} />}
          {current === "Health" && <Health key={activeUser} user={activeUser} demo={demoPersona} localAccount={!!account} copy={copy} onHistoryErased={() => { forgetChat(activeUser); setChatRevision((n) => n + 1); }} />}
          {current === "WhatsApp" && (demoPersona ? <Channels key={activeUser} user={activeUser} /> : <div className="page"><div className="page-head">
            <h2>{copy.app.whatsapp}</h2><p className="sub">{copy.app.whatsappUnavailable}</p>
          </div></div>)}
          {current === "Traces" && <Traces key={role} readOnly={role === "viewer"} onAsk={availableAreas.includes("patient") ? () => go({ area: "patient", tab: "Chat" }) : undefined} />}
          {current === "Evals" && <Evals />}
          {current === "Messages" && <MessageDesk key={role} />}
          {current === "Knowledge" && <Knowledge key={role} readOnly={role === "viewer"} />}
        </>}
      </main>
    </div>
  );
}
