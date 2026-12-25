"use client";

import { useEffect, useState } from "react";
import Clover, { Arrow, Person } from "@/components/Icons";
import { enterAsPersona, getAccount, logIn, signUp } from "@/lib/account";
import { finishGoogle, googleEnabled, isGoogleReturn, startGoogle } from "@/lib/neonAuth";
import { PERSONAS } from "@/lib/personas";
import s from "./auth.module.css";

const demoAuth = process.env.NEXT_PUBLIC_DEMO_AUTH === "true"
  || (process.env.NODE_ENV !== "production" && process.env.NEXT_PUBLIC_DEMO_AUTH !== "false");

type Mode = "login" | "signup";

/** Log in and sign up. Demo builds use email accounts held by the backend, plus the
 *  synthetic demo families; production builds hand off to the identity provider. */
export default function AuthForm({ mode }: { mode: Mode }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [signedIn, setSignedIn] = useState<string | null>(null);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    if (q.get("expired")) setNotice("Your session ended. Please log in again.");
    const a = getAccount();
    if (a) setSignedIn(a.name);
    setReady(true);
    if (!isGoogleReturn()) return;
    setBusy(true);
    finishGoogle().then(() => window.location.assign("/app")).catch(failed);
  }, []);

  function failed(err: unknown) {
    setError(err instanceof Error ? err.message : String(err));
    setBusy(false);
  }

  function google() {
    setError(null);
    setBusy(true);
    startGoogle().catch(failed);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (mode === "signup" && password.length < 8) {
      setError("Use at least 8 characters for your password.");
      return;
    }
    setBusy(true);
    try {
      if (mode === "signup") await signUp({ name: name.trim(), email: email.trim(), password, city: city.trim() });
      else await logIn({ email: email.trim(), password });
      window.location.assign("/app");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  function demo(id: string) {
    enterAsPersona(id);
    window.location.assign("/app");
  }

  const title = mode === "login" ? "Welcome back" : "Create your account";
  const lede = mode === "login"
    ? "Log in to see your family's medicines, lab results and visit notes."
    : "One account for everyone you look after. It takes a minute.";

  return (
    <div className={s.root}>
      <div className={s.sheet}>
        <header className={s.top}>
          <a href="/" className={s.badge} aria-label="Sahay home">
            <Clover size={40} />
          </a>
          <a href="/" className={s.back}>Back to home</a>
          <span className={s.spacer} />
          {mode === "login"
            ? <a href="/signup" className={`${s.pill} ${s.pillOlive} ${s.small}`}>Sign up <Arrow className={s.icon} /></a>
            : <a href="/login" className={`${s.pill} ${s.pillOrange} ${s.small}`}>Log in <Person className={s.icon} /></a>}
        </header>

        <main className={s.main}>
          <section className={s.side} aria-hidden="true">
            <p className={s.sideKicker}>Sahay सहाय</p>
            <p className={s.sideTitle}>Care for the whole <span>family</span></p>
            <ul className={s.sideList}>
              <li>See family medicines and lab results you have access to</li>
              <li>Review an uploaded document before adding it to your record</li>
              <li>Prepare a visit brief to share with a doctor</li>
            </ul>
          </section>

          <section className={s.card} aria-labelledby="auth-title">
            <h1 id="auth-title" className={s.title}>{title}</h1>
            <p className={s.lede}>{lede}</p>
            {notice && <p className={s.notice} role="status">{notice}</p>}
            {signedIn && mode === "login" && (
              <p className={s.notice}>You are signed in as <b>{signedIn}</b>. <a href="/app">Open Sahay</a></p>
            )}

            {demoAuth ? (
              <form className={s.form} method="post" onSubmit={submit}>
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
                {error && <p className={s.error} role="alert">{error}</p>}
                <button type="submit" className={`${s.pill} ${s.pillOlive} ${s.submit}`} aria-busy={busy} disabled={!ready || busy}>
                  {busy ? (mode === "login" ? "Logging in…" : "Creating account…") : mode === "login" ? "Log in" : "Create account"}
                  <Arrow className={s.icon} />
                </button>
                {googleEnabled && (
                  <button type="button" className={`${s.pill} ${s.submit} ${s.google}`} disabled={!ready || busy} onClick={google}>
                    Continue with Google
                  </button>
                )}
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
                <a href="/auth/login?next=/app" className={`${s.pill} ${s.pillOlive} ${s.submit}`}>
                  Continue with secure sign-in <Arrow className={s.icon} />
                </a>
                <p className={s.switch}>Your account is managed by your care provider&apos;s sign-in.</p>
              </div>
            )}

            {demoAuth && (
              <div className={s.demo}>
                <p className={s.demoHead}>Or explore a demo family</p>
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
    </div>
  );
}
