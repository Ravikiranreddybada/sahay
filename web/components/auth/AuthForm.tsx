"use client";

import { useEffect, useState } from "react";
import Clover, { Arrow } from "@/components/Icons";
import { enterAsPersona, getAccount, logIn, signUp } from "@/lib/account";
import { finishGoogle, googleEnabled, isGoogleReturn, startGoogle } from "@/lib/neonAuth";
import { wakeServer } from "@/lib/wake";
import { PERSONAS } from "@/lib/personas";
import s from "./auth.module.css";

const demoAuth = process.env.NEXT_PUBLIC_DEMO_AUTH === "true"
  || (process.env.NODE_ENV !== "production" && process.env.NEXT_PUBLIC_DEMO_AUTH !== "false");

type Mode = "login" | "signup";
type Pending = "email" | "google" | null;

/** Google's "G", in the colours its sign-in button rules ask for. */
function GoogleLogo() {
  return (
    <svg width="20" height="20" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}

/** Log in and sign up. Demo builds use email accounts held by the backend, plus the
 *  synthetic demo families; production builds hand off to the identity provider. */
export default function AuthForm({ mode }: { mode: Mode }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("");
  const [show, setShow] = useState(false);
  const [pending, setPending] = useState<Pending>(null);
  const [ready, setReady] = useState(false);
  const [waking, setWaking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [signedIn, setSignedIn] = useState<string | null>(null);
  const busy = pending !== null;

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    if (q.get("expired")) setNotice("Your session ended. Please log in again.");
    const a = getAccount();
    if (a) setSignedIn(a.name);
    setReady(true);
    void wakeServer(setWaking);
    if (!isGoogleReturn()) return;
    setPending("google");
    finishGoogle().then(() => window.location.assign("/app")).catch(failed);
  }, []);

  // Back from Google's page can restore this one as it was left, with every button off.
  useEffect(() => {
    const restored = (e: PageTransitionEvent) => { if (e.persisted) setPending(null); };
    window.addEventListener("pageshow", restored);
    return () => window.removeEventListener("pageshow", restored);
  }, []);

  function failed(err: unknown) {
    setError(err instanceof Error ? err.message : String(err));
    setPending(null);
  }

  function google() {
    setError(null);
    setPending("google");
    startGoogle().catch(failed);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (mode === "signup" && password.length < 8) {
      setError("Use at least 8 characters for your password.");
      return;
    }
    setPending("email");
    try {
      if (mode === "signup") await signUp({ name: name.trim(), email: email.trim(), password, city: city.trim() });
      else await logIn({ email: email.trim(), password });
      window.location.assign("/app");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setPending(null);
    }
  }

  function demo(id: string) {
    enterAsPersona(id);
    window.location.assign("/app");
  }

  const title = mode === "login" ? "Welcome back" : "Create your account";
  const lede = mode === "login"
    ? "Log in to Sahay"
    : "One account for everyone you look after";

  return (
    <div className={s.root}>
      <main className={s.main}>
        <section className={s.card} aria-labelledby="auth-title">
          <a href="/" className={s.badge} aria-label="Sahay home"><Clover size={36} /></a>
          <h1 id="auth-title" className={s.title}>{title}</h1>
          <p className={s.lede}>{lede}</p>
          {notice && <p className={s.notice} role="status">{notice}</p>}
          {waking && <p className={s.notice} role="status">Waking the server. The free demo can take up to a minute.</p>}
          {signedIn && mode === "login" && (
            <p className={s.notice}>You are signed in as <b>{signedIn}</b>. <a href="/app">Open Sahay</a></p>
          )}

          {demoAuth ? (
            <form className={s.form} method="post" onSubmit={submit}>
              {error && <p className={s.error} role="alert">{error}</p>}
              {googleEnabled && (
                <>
                  <button type="button" className={`${s.pill} ${s.google}`} aria-busy={pending === "google"} disabled={!ready || busy} onClick={google}>
                    <GoogleLogo />
                    {pending === "google" ? "Signing in with Google…" : "Continue with Google"}
                  </button>
                  <p className={s.or}><span>or</span></p>
                </>
              )}
              {mode === "signup" && (
                <label className={s.field}>
                  <span>Your name</span>
                  <input name="name" autoComplete="name" required disabled={!ready} maxLength={80} value={name} onChange={(e) => setName(e.target.value)} />
                </label>
              )}
              <label className={s.field}>
                <span>Email</span>
                <input name="email" type="email" autoComplete="email" required disabled={!ready} maxLength={200} value={email} onChange={(e) => setEmail(e.target.value)} />
              </label>
              <div className={s.field}>
                <label htmlFor={`${mode}-password`}>Password</label>
                <span className={s.pw}>
                  <input
                    id={`${mode}-password`}
                    name="password"
                    type={show ? "text" : "password"}
                    autoComplete={mode === "signup" ? "new-password" : "current-password"}
                    required
                    disabled={!ready}
                    minLength={mode === "signup" ? 8 : 1}
                    maxLength={200}
                    aria-describedby={mode === "signup" ? "password-hint" : undefined}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                  />
                  <button type="button" className={s.showBtn} disabled={!ready} onClick={() => setShow((v) => !v)} aria-pressed={show} aria-controls={`${mode}-password`}>
                    {show ? "Hide" : "Show"}
                  </button>
                </span>
                {mode === "signup" && <small id="password-hint">At least 8 characters.</small>}
              </div>
              {mode === "signup" && (
                <label className={s.field}>
                  <span>City <em>(optional)</em></span>
                  <input name="city" autoComplete="address-level2" disabled={!ready} maxLength={80} value={city} onChange={(e) => setCity(e.target.value)} />
                </label>
              )}
              <button type="submit" className={`${s.pill} ${s.pillOlive}`} aria-busy={pending === "email"} disabled={!ready || busy}>
                {pending === "email" ? (mode === "login" ? "Logging in…" : "Creating account…") : mode === "login" ? "Log in" : "Create account"}
              </button>
              <p className={s.switch}>
                {mode === "login"
                  ? <>New to Sahay? <a href="/signup">Create an account</a></>
                  : <>Already have an account? <a href="/login">Log in</a></>}
              </p>
              {mode === "login" && (
                <details className={s.fine}>
                  <summary>Trouble signing in?</summary>
                  <p>Email password reset is unavailable in this demo.{googleEnabled && " If you created your account with Google, use Continue with Google."} You can also explore a sample family below.</p>
                </details>
              )}
            </form>
          ) : (
            <div className={s.form}>
              <a href="/auth/login?next=/app" className={`${s.pill} ${s.pillOlive}`}>
                Continue with secure sign-in <Arrow className={s.icon} />
              </a>
              <p className={s.switch}>Your account is managed by your care provider&apos;s sign-in.</p>
            </div>
          )}

          {demoAuth && (
            <div className={s.demo}>
              <p className={s.demoHead}>Or try a demo family</p>
              <ul className={s.demoList}>
                {PERSONAS.map((p) => (
                  <li key={p.id}>
                    <button type="button" onClick={() => demo(p.id)}>
                      <b>{p.name}</b>
                      <span>{p.place} · {p.note}</span>
                    </button>
                  </li>
                ))}
                <li>
                  <button type="button" onClick={() => demo("ops")}>
                    <b>Operations team</b>
                    <span>Traces, quality checks and the knowledge base</span>
                  </button>
                </li>
              </ul>
              <p className={s.fine}>Demo families use sample records. New accounts start empty. Add sample records in Health and use made-up details in this demo.</p>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
