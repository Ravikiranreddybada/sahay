/**
 * Demo sign-in state kept in the browser (demo builds only, NEXT_PUBLIC_DEMO_AUTH=true).
 *
 * Two ways in: an email + password account created on /signup (stored by the backend,
 * hashed), or one of the synthetic demo families picked on /login. Production builds sign
 * in through the identity provider and never read this.
 */

export type Account = { token: string; sub: string; name: string; city: string; email: string };

const ACCOUNT = "sahay.account";
const PERSONA = "sahay.persona";

function read<T>(key: string): T | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

/** The signed-in account, or null when the token is missing or expired. */
export function getAccount(): Account | null {
  const a = read<Account>(ACCOUNT);
  if (!a?.token) return null;
  try {
    const claims = JSON.parse(atob(a.token.split(".")[0].replace(/-/g, "+").replace(/_/g, "/"))) as { exp?: number };
    if (claims.exp && claims.exp * 1000 < Date.now()) {
      window.localStorage.removeItem(ACCOUNT);
      return null;
    }
  } catch {
    return null;
  }
  return a;
}

/** The demo family picked on the login page, if any. */
export function getPersonaChoice(): string | null {
  return read<string>(PERSONA);
}

/** Remember the demo family (or "ops") in view. A signed-in account stays and wins over it. */
export function choosePersona(id: string) {
  window.localStorage.setItem(PERSONA, JSON.stringify(id));
}

/** Enter as a demo family on purpose, which leaves any signed-in account. */
export function enterAsPersona(id: string) {
  window.localStorage.removeItem(ACCOUNT);
  choosePersona(id);
}

// Set once this page has signed out on purpose, until it loads again.
let leaving = false;

/** True after a deliberate sign-out: requests still in flight must not report an expired session. */
export function isSigningOut(): boolean {
  return leaving;
}

export function signOutLocal() {
  leaving = true;
  window.localStorage.removeItem(ACCOUNT);
  window.localStorage.removeItem(PERSONA);
}

async function call(path: string, body: unknown): Promise<Account> {
  const r = await fetch(`/api/v1/auth/${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = (await r.json().catch(() => ({}))) as Partial<Account> & { detail?: unknown };
  if (!r.ok) {
    const d = data.detail;
    if (typeof d === "string" && d !== "Not Found") throw new Error(d);
    if (Array.isArray(d)) throw new Error("Please check the details you entered.");
    if (r.status === 429) throw new Error("Too many attempts. Please wait a minute and try again.");
    throw new Error("Sahay can’t reach its service right now. Please try again in a minute.");
  }
  const account = data as Account;
  window.localStorage.removeItem(PERSONA);
  window.localStorage.setItem(ACCOUNT, JSON.stringify(account));
  return account;
}

export const signUp = (body: { name: string; email: string; password: string; city: string }) => call("dev-signup", body);
export const logIn = (body: { email: string; password: string }) => call("dev-signin", body);
export const logInWithNeon = (token: string) => call("neon", { token });
