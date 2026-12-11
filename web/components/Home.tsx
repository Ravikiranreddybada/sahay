"use client";
import { useEffect, useState } from "react";
import { Channels } from "@/components/Channels";
import { Chat } from "@/components/Chat";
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
  const [locale, setLocale] = useState<Locale>("en");
  const [connection, setConnection] = useState<"offline" | "reconnected" | null>(null);
  const copy = messages[locale];
  const [tab, setTab] = useState<Record<Area, string>>({ patient: "Chat", office: "Traces" });
  const [user, setUser] = useState<string>(PERSONAS[0].id);
  const [meta, setMeta] = useState<Meta | null | undefined>(undefined);
  const [session, setSession] = useState<Session | undefined>(demoAuthEnabled ? { authenticated: true, sub: user, role: "ops" } : undefined);
  const [account, setAccount] = useState<Account | null>(null);
  const [role, setRole] = useState<"ops" | "viewer" | null>(null);
  // Demo builds: pick up who signed in on /login or /signup (kept in this browser).
  useEffect(() => {
    if (!demoAuthEnabled) return;
    const a = getAccount();
    const choice = getPersonaChoice();
    setAccount(a);
    if (choice === "ops") setArea("office");
    else if (choice && (PERSONAS.some((p) => p.id === choice) || choice === a?.sub)) setUser(choice);
    else if (a) setUser(a.sub);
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
    signOutLocal();
    forgetSessions();
    window.location.assign("/");
  }
  useEffect(() => {
    if (!demoAuthEnabled && !(session?.authenticated && session.role === "ops")) {
      setMeta(null);
      return;
    }
    getJSON<Meta>("v1/meta", "ops").then(setMeta).catch(() => setMeta(null));
    if (demoAuthEnabled) opsRole().then(setRole).catch(() => setRole(null));
  }, [session]);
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
  const availableAreas = demoAuthEnabled ? (Object.keys(AREAS) as Area[]) : session?.authenticated && session.role === "ops" ? ["office"] as Area[] : ["patient"] as Area[];
  const current = tab[area];
  const authenticated = demoAuthEnabled || session?.authenticated === true;
  const activeUser = demoAuthEnabled ? user : session?.authenticated ? session.sub : "";

  async function signOut() {
    const response = await fetch("/auth/logout", { method: "POST", credentials: "same-origin" });
    const result = await response.json() as { logout_url?: string | null };
    window.location.assign(result.logout_url || "/");
  }

  return (
    <div className={`app area-${area}${navOpen ? " nav-open" : ""}`} lang={locale === "hinglish" ? "hi-Latn" : locale}>
      <aside className="side" aria-label="Sahay">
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
          <button type="button" className="round side-close" onClick={() => setNavOpen(false)} aria-label="Close menu"><Cross size={16} /></button>
        </div>
        <div className="areas" role="tablist" aria-label={copy.app.area}>
          {availableAreas.map((a) => (
            <button key={a} role="tab" aria-selected={area === a} className="area" onClick={() => pickArea(a)}>{a === "patient" ? copy.app.patient : copy.app.operations}</button>
          ))}
        </div>
        <nav className="nav" role="tablist" aria-label={area === "patient" ? copy.app.patient : copy.app.operations}>
          {AREAS[area].tabs.map((t) => {
            const Icon = TAB_ICON[t];
            return (
              <button key={t} role="tab" className="nav-item" aria-selected={current === t} onClick={() => { setTab({ ...tab, [area]: t }); setNavOpen(false); }}>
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
            {demoAuthEnabled && <span className="avatar" aria-hidden>{area === "patient" ? initials(persona(user).name) : "OP"}</span>}
            {!demoAuthEnabled ? (
              session?.authenticated ? <div className="who">
                <span className="label">Signed in securely</span><span className="who-ops">{session.role === "ops" ? "Operations" : "Member"}</span>
                <button type="button" className="signout" onClick={signOut}>{copy.app.signOut}</button>
              </div> : <a className="who" href="/auth/login?next=/app">
                <span className="label">{copy.app.secureAccess}</span><span className="who-ops">{session === undefined ? "Checking…" : copy.app.signIn}</span>
              </a>
            ) : area === "patient" ? (
              <div className="who">
                <label className="who-pick">
                  <span className="label">Signed in as</span>
                  <select value={user} onChange={(e) => pickUser(e.target.value)} aria-label="Signed in as">
                    {account && <optgroup label="Your account"><option value={account.sub}>{account.name}</option></optgroup>}
                    <optgroup label="Demo families">
                      {PERSONAS.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.id}</option>)}
                    </optgroup>
                  </select>
                </label>
                <button type="button" className="signout" onClick={demoSignOut}>{copy.app.signOut}</button>
              </div>
            ) : <div className="who"><span className="label">Signed in as</span><span className="who-ops">Operations</span>
                <button type="button" className="signout" onClick={demoSignOut}>{copy.app.signOut}</button></div>}
          </div>
        </div>
      </aside>
      {navOpen && <button className="side-scrim" aria-label="Close menu" onClick={() => setNavOpen(false)} />}
      <main className="main">
        {current !== "Chat" && <div className="mobile-bar">
          <button type="button" className="round" onClick={() => setNavOpen(true)} aria-label={copy.chat.menu}><Menu size={19} /></button>
          <span className="mobile-title">{copy.app[current.toLowerCase() as keyof typeof copy.app]}</span>
        </div>}
        {connection && <div className="connection-banner" role="status" aria-live="polite">{connection === "offline" ? copy.app.offline : copy.app.reconnected}</div>}
        {!authenticated ? <section className="page"><div className="closed"><h2>{session === undefined ? "Checking your secure session…" : copy.app.signInPrompt}</h2>{session !== undefined && <p><a className="btn primary" href="/auth/login?next=/app">{copy.app.signIn}</a></p>}</div></section> : <>
          {/* Chat stays mounted so a conversation survives a look at Health or Operations. */}
          <div className="keep" hidden={current !== "Chat"}><Chat key={activeUser} user={activeUser} demo={demoAuthEnabled} copy={copy} onMenu={() => setNavOpen(true)} /></div>
          {area === "office" && role === "viewer" && <OpsAccess onUnlocked={() => setRole("ops")} />}
          {current === "Health" && <Health user={activeUser} demo={demoAuthEnabled} />}
          {current === "WhatsApp" && <Channels user={activeUser} />}
          {current === "Traces" && <Traces key={role} readOnly={role === "viewer"} />}
          {current === "Evals" && <Evals />}
          {current === "Knowledge" && <Knowledge key={role} readOnly={role === "viewer"} />}
        </>}
      </main>
    </div>
  );
}
