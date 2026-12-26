import { SSEDecoder } from "./stream";
import { getAccount, isSigningOut } from "./account";
export type Tool = { tool: string; args: Record<string, unknown>; ok: boolean };
export type Evidence = { id: string; score: number | null; stale: boolean | null };
export type Totals = { latency_ms: number; before_ms?: number; tokens_in: number; tokens_out: number; cost_usd: number; llm_calls: number; tool_calls: number };
export type PendingAction = { type: "confirm"; tool: string; args: Record<string, unknown>; summary: string };

/** One open time or one appointment that the person can choose. ``send`` is the message the choice sends. */
export type Choice = { title: string; when: string; mode?: string | null; fee?: number | null; action: string; send: string };

export type TurnResult = {
  status: "answered" | "needs_confirmation" | "escalated" | "consent_required";
  thread_id: string;
  trace_id: string;
  answer: string;
  intent?: string;
  confidence?: number;
  citations: string[];
  grounded?: boolean;
  abstained?: boolean;
  cache_hit?: boolean;
  stale_sources?: string[];
  handoff_ticket?: string | null;
  follow_up?: string | null;
  choices?: Choice[];
  tools?: Tool[];
  evidence?: Evidence[];
  verifier_problems?: string[];
  scorecard?: Record<string, boolean> | null;
  pii_redacted?: Record<string, number>;
  read_only?: boolean;
  degraded?: boolean;
  pending_action: PendingAction | null;
  totals: Totals;
  mode: string;
};

export type Span = {
  span_id: string;
  parent_id: string | null;
  name: string;
  kind: "node" | "llm" | "tool" | "retrieval" | "guard";
  status: string;
  offset_ms: number;
  duration_ms: number;
  attributes: Record<string, unknown>;
};
export type Trace = { trace_id: string; thread_id: string; user_id: string; query: string; started_at: number; meta: Record<string, unknown>; totals: Totals; spans: Span[] };
export type TraceRow = { trace_id: string; thread_id: string; user_id: string; query: string; started_at: number; intent: string | null; latency_ms: number; cost_usd: number; grounded: number };

// ---------------------------------------------------------------- sessions
// The backend never trusts a user_id in a request body. Production requests use the
// server-managed, HttpOnly session cookie supplied by the identity provider. The
// synthetic demo flow is deliberately opt-in, so a production browser can never mint
// a bearer token for an arbitrary member (or the ops role).
type Session = { token: string; role: "member" | "ops" | "viewer"; sub: string; visitor?: string };
const sessions = new Map<string, Session>();
// Local development remains zero-config, but every production build defaults to
// real authentication. A demo deployment must explicitly opt in at build time.
const demoAuthEnabled = process.env.NEXT_PUBLIC_DEMO_AUTH === "true"
  || (process.env.NODE_ENV !== "production" && process.env.NEXT_PUBLIC_DEMO_AUTH !== "false");

/** The signed-in person of a live client. Never a demo session. */
export const WORKSPACE = "workspace";
const STAFF_EMAIL = "sahay.staffEmail";
/** On a developer's computer an e-mail address stands in for the identity provider. No build that is served has this. */
export const devSignIn = demoAuthEnabled && process.env.NODE_ENV !== "production";
/** scripts/showcase.sh: the made-up hospital. Like the developer sign-in, no served build has it. */
export const showcase = devSignIn && process.env.NEXT_PUBLIC_SHOWCASE === "true";
/** A served demo has no client workspaces, because it has no real sign-in. */
export const workspaceAvailable = devSignIn || !demoAuthEnabled;

const VISITOR = "sahay.visitor";
const OPS_KEY = "sahay.opsKey";

function stored(area: "localStorage" | "sessionStorage", key: string): string | null {
  return typeof window === "undefined" ? null : window[area].getItem(key);
}

/** A demo identity inside one organisation, for example "U1001@sunrise" or "ops@sunrise" (its console). */
export const inOrg = (persona: string, org: string): As => `${persona}@${org}`;

// One sign-in at a time: the first one names this visitor, and the rest must reuse that name.
let queue: Promise<unknown> = Promise.resolve();
export function signIn(persona: string): Promise<Session> {
  const cached = sessions.get(persona);
  if (cached) return Promise.resolve(cached);
  const next = queue.then(() => newSession(persona));
  queue = next.catch(() => undefined);
  return next;
}

/** "viewer" (read-only, own activity) unless this tab holds the operations key. */
export async function opsRole(): Promise<"ops" | "viewer"> {
  return (await signIn("ops")).role === "ops" ? "ops" : "viewer";
}

export async function unlockOps(key: string): Promise<void> {
  window.sessionStorage.setItem(OPS_KEY, key);
  sessions.delete("ops");
  await signIn("ops"); // throws, and forgets the key, if it is wrong
}

export function forgetSessions() {
  sessions.clear();
  if (typeof window !== "undefined") window.sessionStorage.removeItem(OPS_KEY);
}

export async function devStaffSignIn(email: string): Promise<void> {
  window.sessionStorage.setItem(STAFF_EMAIL, email.trim());
  sessions.delete(WORKSPACE);
  try {
    await signIn(WORKSPACE);
  } catch (e) {
    window.sessionStorage.removeItem(STAFF_EMAIL);
    throw e;
  }
}

/** Leaves the workspace, and gives the address to go to next. */
export async function leaveWorkspace(): Promise<string> {
  if (demoAuthEnabled) {
    window.sessionStorage.removeItem(STAFF_EMAIL);
    sessions.delete(WORKSPACE);
    return "/workspace";
  }
  const r = await fetch("/auth/logout", { method: "POST", credentials: "same-origin" });
  if (!r.ok) throw new Error("You are still signed in. Please try again.");
  return ((await r.json()) as { logout_url?: string | null }).logout_url || "/workspace";
}

async function workspaceSession(): Promise<Session> {
  const email = stored("sessionStorage", STAFF_EMAIL);
  if (!email || !devSignIn) throw new SignInNeededError("Please sign in.");
  const r = await fetch("/api/v1/auth/dev-staff", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email }) });
  if (!r.ok) throw new Error(r.status === 404 ? "This server has no client workspaces. Start it with SAHAY_PLATFORM_LIVE=true." : readable((await r.json().catch(() => ({}))).detail, r.status));
  const s = (await r.json()) as Session;
  sessions.set(WORKSPACE, s);
  return s;
}

async function newSession(persona: string): Promise<Session> {
  if (!demoAuthEnabled) {
    throw new Error("Demo sign-in is disabled. Sign in through the configured identity provider.");
  }
  const cached = sessions.get(persona);
  if (cached) return cached;
  if (persona === WORKSPACE) return workspaceSession();
  // An email account made on /signup carries its own token; it cannot use dev-login.
  const [who, org] = persona.split("@");
  const account = org ? null : getAccount();
  if (account && account.sub === persona) {
    const s: Session = { token: account.token, role: "member", sub: account.sub };
    sessions.set(persona, s);
    return s;
  }
  if (!["U1001", "U1002", "U1003", "ops"].includes(who)) {
    if (typeof window !== "undefined" && !isSigningOut()) window.location.assign("/login?expired=1");
    throw new Error("Your session has ended. Please log in again.");
  }
  // The visitor token keeps one private copy of the demo records for this browser.
  const headers: Record<string, string> = { "content-type": "application/json" };
  const opsKey = persona === "ops" ? stored("sessionStorage", OPS_KEY) : null;
  if (opsKey) headers["x-ops-key"] = opsKey;
  const visitor = stored("localStorage", VISITOR);
  const r = await fetch("/api/v1/auth/dev-login", { method: "POST", headers, body: JSON.stringify({ persona: who, visitor, ...(org ? { org } : {}) }) });
  if (!r.ok) {
    if (opsKey && r.status === 403) window.sessionStorage.removeItem(OPS_KEY);
    throw new Error(readable((await r.json().catch(() => ({}))).detail, r.status));
  }
  const s = (await r.json()) as Session;
  if (s.visitor && typeof window !== "undefined") window.localStorage.setItem(VISITOR, s.visitor);
  sessions.set(persona, s);
  return s;
}

/** Which identity a call runs as: a member persona id (U1001…), "ops", or either one inside an organisation (see inOrg). */
export type As = string;

/** The API wants a fresh sign-in before an irreversible action such as erasure. */
export class ReauthRequiredError extends Error {}
/** Nobody is signed in, or the session has ended. */
export class SignInNeededError extends Error {}

// Bare framework errors ("Not Found", "502") mean the service is unreachable, not
// that the person did something wrong. Say that plainly instead of echoing a code.
const UNREACHABLE = "Sahay can’t reach its service right now. Please try again in a minute.";
function readable(detail: unknown, status: number): string {
  if (typeof detail !== "string") return status >= 500 || status === 404 ? UNREACHABLE : `Something went wrong (${status}).`;
  return detail === "Not Found" || /^\d{3}$/.test(detail) ? UNREACHABLE : detail;
}

async function failure(r: Response): Promise<Error> {
  const detail = readable((await r.json().catch(() => ({}))).detail, r.status);
  if (r.headers.get("x-reauth-required")) return new ReauthRequiredError(detail);
  return r.status === 401 ? new SignInNeededError(detail) : new Error(detail);
}

async function authed(as: As, path: string, init: RequestInit = {}): Promise<Response> {
  // In production the proxy forwards the HttpOnly session cookie. `as` is only a
  // demo selector and is intentionally ignored: identity and roles come from the
  // server-side session rather than browser-controlled input.
  if (!demoAuthEnabled) {
    const r = await fetch(`/api/${path}`, {
      ...init,
      cache: "no-store",
      credentials: "same-origin",
      headers: { ...(init.headers ?? {}) },
    });
    if (!r.ok) throw await failure(r);
    return r;
  }
  const go = async () => {
    const { token } = await signIn(as);
    return fetch(`/api/${path}`, { ...init, cache: "no-store", credentials: "same-origin", headers: { ...(init.headers ?? {}), authorization: `Bearer ${token}` } });
  };
  let r = await go();
  if (r.status === 401 || r.headers.get("x-reauth-required")) {
    sessions.delete(as); // expired, too old for this action, or a new secret: sign in again once
    r = await go();
  }
  if (!r.ok) throw await failure(r);
  return r;
}

export async function getJSON<T>(path: string, as: As = "ops"): Promise<T> {
  return (await authed(as, path)).json();
}

export async function postJSON<T>(path: string, body: unknown, as: As = "ops"): Promise<T> {
  return (await authed(as, path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) })).json();
}

export async function postForm<T>(path: string, body: FormData, as: As): Promise<T> {
  return (await authed(as, path, { method: "POST", body })).json();
}

export async function delJSON<T>(path: string, as: As): Promise<T> {
  return (await authed(as, path, { method: "DELETE" })).json();
}

/** Saves a file of the API. The session can be a header, so a plain link would not be signed in. */
export async function saveFile(path: string, as: As, name: string): Promise<void> {
  const url = URL.createObjectURL(await (await authed(as, path)).blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000); // some browsers start the download a moment later
}

export async function publicJSON<T>(path: string): Promise<T> {
  const r = await fetch(`/api/${path}`, { cache: "no-store" });
  if (!r.ok) throw new Error(readable(undefined, r.status));
  return r.json();
}

/** A question from the chat on a client's website. No session goes with it. */
export async function askWidget(key: string, message: string): Promise<{ answer: string; emergency: boolean; sources: string[] }> {
  const r = await fetch(`/api/v1/widget/${key}/ask`, { method: "POST", credentials: "omit", headers: { "content-type": "application/json" }, body: JSON.stringify({ message }) });
  if (!r.ok) throw await failure(r);
  return r.json();
}

/** The checked answer, sent a moment before the turn is saved. `whole` text must not be revealed word by word. */
type OnText = (text: string, whole: boolean) => void;

/** POST + parse an SSE stream of node events (chat turns and confirmations). */
async function streamTurn(as: As, path: string, body: unknown, onNode?: (node: string) => void, onText?: OnText): Promise<TurnResult> {
  const r = await authed(as, path, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  if (!r.body) throw new Error("no response body");
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  const events = new SSEDecoder();
  let final: TurnResult | null = null;
  const accept = (ev: { type: string; node?: string; text?: string; whole?: boolean; result?: TurnResult }) => {
    if (ev.type === "text" && ev.text) onText?.(ev.text, !!ev.whole);
    if (ev.type === "node" && ev.node) onNode?.(ev.node);
    if (ev.type === "final" && ev.result) final = ev.result;
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    for (const ev of events.push(dec.decode(value, { stream: true }))) accept(ev);
  }
  for (const ev of events.push(dec.decode())) accept(ev);
  for (const ev of events.finish()) accept(ev);
  if (!final) throw new Error("The answer was cut off before it finished. Please ask again.");
  return final;
}

export const streamChat = (as: As, body: { thread_id: string; message: string }, onNode?: (n: string) => void, onText?: OnText) =>
  streamTurn(as, "v1/chat/stream", body, onNode, onText);

export const streamConfirm = (as: As, body: { thread_id: string; approved: boolean }, onNode?: (n: string) => void, onText?: OnText) =>
  streamTurn(as, "v1/chat/confirm/stream", body, onNode, onText);
