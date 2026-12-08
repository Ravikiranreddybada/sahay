import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { createRemoteJWKSet, jwtVerify } from "jose";

const TRANSACTION_TTL_SECONDS = 10 * 60;
const MAX_SESSION_SECONDS = 8 * 60 * 60;

type Discovery = {
  issuer: string;
  authorization_endpoint: string;
  token_endpoint: string;
  jwks_uri: string;
  end_session_endpoint?: string;
  revocation_endpoint?: string;
};

type Transaction = {
  state: string;
  nonce: string;
  verifier: string;
  returnTo: string;
  expiresAt: number;
};

export type SessionProfile = {
  sub: string;
  role: "member" | "ops";
  expiresAt: number;
};

export const SESSION_COOKIE = "__Host-sahay-session";
export const TRANSACTION_COOKIE = "__Host-sahay-oidc";
export const PROFILE_COOKIE = "__Host-sahay-profile";
export const REFRESH_COOKIE = "__Host-sahay-refresh";
export const ID_TOKEN_COOKIE = "__Host-sahay-id-token";

function required(name: "OIDC_ISSUER" | "OIDC_CLIENT_ID" | "OIDC_API_AUDIENCE" | "OIDC_REDIRECT_URI" | "OIDC_STATE_SECRET"): string {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is required for production sign-in.`);
  return value;
}

function randomUrlSafe(bytes = 32): string {
  return randomBytes(bytes).toString("base64url");
}

function pkceChallenge(verifier: string): string {
  return createHash("sha256").update(verifier).digest("base64url");
}

function localReturnPath(value: string | null): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/auth/")) return "/app";
  return value;
}

export function constantTimeEqual(left: string, right: string): boolean {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  return a.length === b.length && timingSafeEqual(a, b);
}

function signed(value: string): string {
  return createHmac("sha256", required("OIDC_STATE_SECRET")).update(value).digest("base64url");
}

export function beginTransaction(returnTo: string | null): { transaction: Transaction; challenge: string } {
  const verifier = randomUrlSafe(48);
  return {
    transaction: {
      state: randomUrlSafe(),
      nonce: randomUrlSafe(),
      verifier,
      returnTo: localReturnPath(returnTo),
      expiresAt: Math.floor(Date.now() / 1000) + TRANSACTION_TTL_SECONDS,
    },
    challenge: pkceChallenge(verifier),
  };
}

export function serializeTransaction(transaction: Transaction): string {
  const body = Buffer.from(JSON.stringify(transaction)).toString("base64url");
  return `${body}.${signed(body)}`;
}

export function parseTransaction(value: string | undefined): Transaction | null {
  if (!value) return null;
  const [body, mac, ...extra] = value.split(".");
  if (!body || !mac || extra.length || !constantTimeEqual(mac, signed(body))) return null;
  try {
    const parsed = JSON.parse(Buffer.from(body, "base64url").toString("utf8")) as Transaction;
    if (!parsed.state || !parsed.nonce || !parsed.verifier || typeof parsed.returnTo !== "string" || parsed.expiresAt < Date.now() / 1000) return null;
    return { ...parsed, returnTo: localReturnPath(parsed.returnTo) };
  } catch {
    return null;
  }
}

export function redirectUri(): string {
  const uri = new URL(required("OIDC_REDIRECT_URI"));
  if (uri.protocol !== "https:") throw new Error("OIDC_REDIRECT_URI must use HTTPS.");
  return uri.toString();
}

export async function discovery(): Promise<Discovery> {
  const issuer = new URL(required("OIDC_ISSUER"));
  if (issuer.protocol !== "https:") throw new Error("OIDC_ISSUER must use HTTPS.");
  const response = await fetch(new URL(".well-known/openid-configuration", `${issuer.toString().replace(/\/$/, "")}/`), { cache: "no-store" });
  if (!response.ok) throw new Error("Identity provider discovery failed.");
  const document = await response.json() as Partial<Discovery>;
  if (document.issuer !== issuer.toString().replace(/\/$/, "") || !document.authorization_endpoint || !document.token_endpoint || !document.jwks_uri) {
    throw new Error("Identity provider discovery is incomplete or has an unexpected issuer.");
  }
  for (const endpoint of [document.authorization_endpoint, document.token_endpoint, document.jwks_uri]) {
    if (new URL(endpoint).protocol !== "https:") throw new Error("Identity provider endpoints must use HTTPS.");
  }
  return document as Discovery;
}

function profileFromClaims(claims: Record<string, unknown>, expiresAt: number): SessionProfile {
  const sub = typeof claims.sub === "string" ? claims.sub : "";
  const roleClaim = process.env.OIDC_ROLE_CLAIM ?? "roles";
  const rawRoles = claims[roleClaim] ?? claims.role;
  const roles = typeof rawRoles === "string" ? [rawRoles] : Array.isArray(rawRoles) ? rawRoles.filter((role): role is string => typeof role === "string") : [];
  const isOps = roles.includes(process.env.OIDC_OPS_ROLE ?? "ops");
  if (isOps) {
    const rawAmr = claims.amr;
    const amr = typeof rawAmr === "string" ? [rawAmr] : Array.isArray(rawAmr) ? rawAmr.filter((value): value is string => typeof value === "string") : [];
    const accepted = (process.env.OIDC_OPS_MFA_VALUES ?? "mfa,otp,webauthn,hwk").split(",").map((value) => value.trim()).filter(Boolean);
    // Match the API rule before presenting an operations workspace. A role claim
    // alone is insufficient for sensitive care-operations access.
    if (!amr.some((value) => accepted.includes(value))) throw new Error("Operations sign-in requires a multi-factor authentication assertion.");
  }
  return { sub, role: isOps ? "ops" : "member", expiresAt };
}

export async function exchangeCode(code: string, transaction: Transaction): Promise<{ accessToken: string; idToken: string; refreshToken?: string; maxAge: number; profile: SessionProfile }> {
  const config = await discovery();
  const params = new URLSearchParams({
    grant_type: "authorization_code",
    code,
    redirect_uri: redirectUri(),
    client_id: required("OIDC_CLIENT_ID"),
    code_verifier: transaction.verifier,
  });
  const clientSecret = process.env.OIDC_CLIENT_SECRET;
  if (clientSecret) params.set("client_secret", clientSecret);
  const response = await fetch(config.token_endpoint, {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded", accept: "application/json" },
    body: params,
    cache: "no-store",
  });
  if (!response.ok) throw new Error("Identity provider rejected the authorization code.");
  const tokens = await response.json() as { access_token?: string; expires_in?: number; id_token?: string; refresh_token?: string; token_type?: string };
  if (!tokens.access_token || !tokens.id_token || tokens.token_type?.toLowerCase() !== "bearer") throw new Error("Identity provider returned an incomplete token response.");
  const { payload } = await jwtVerify(tokens.id_token, createRemoteJWKSet(new URL(config.jwks_uri)), {
    issuer: config.issuer,
    audience: required("OIDC_CLIENT_ID"),
  });
  if (typeof payload.nonce !== "string" || !constantTimeEqual(payload.nonce, transaction.nonce)) throw new Error("Identity provider nonce validation failed.");
  // The API expects a signed JWT for its own audience. Reject opaque or
  // wrong-audience access tokens before creating a browser session.
  const { payload: accessClaims } = await jwtVerify(tokens.access_token, createRemoteJWKSet(new URL(config.jwks_uri)), {
    issuer: config.issuer,
    audience: required("OIDC_API_AUDIENCE"),
  });
  const maxAge = Math.min(Math.max(60, Number(tokens.expires_in) || 3600), MAX_SESSION_SECONDS);
  const profile = profileFromClaims(accessClaims as Record<string, unknown>, Math.floor(Date.now() / 1000) + maxAge);
  if (!profile.sub) throw new Error("Identity provider access token is missing a subject.");
  return { accessToken: tokens.access_token, idToken: tokens.id_token, refreshToken: tokens.refresh_token, maxAge, profile };
}

export async function refreshAccessToken(refreshToken: string): Promise<{ accessToken: string; refreshToken?: string; maxAge: number; profile: SessionProfile }> {
  const config = await discovery();
  const params = new URLSearchParams({ grant_type: "refresh_token", refresh_token: refreshToken, client_id: required("OIDC_CLIENT_ID") });
  const clientSecret = process.env.OIDC_CLIENT_SECRET;
  if (clientSecret) params.set("client_secret", clientSecret);
  const response = await fetch(config.token_endpoint, { method: "POST", headers: { "content-type": "application/x-www-form-urlencoded" }, body: params, cache: "no-store" });
  if (!response.ok) throw new Error("Identity provider rejected the refresh token.");
  const tokens = await response.json() as { access_token?: string; expires_in?: number; refresh_token?: string; token_type?: string };
  if (!tokens.access_token || tokens.token_type?.toLowerCase() !== "bearer") throw new Error("Identity provider returned an incomplete refresh response.");
  const { payload } = await jwtVerify(tokens.access_token, createRemoteJWKSet(new URL(config.jwks_uri)), {
    issuer: config.issuer, audience: required("OIDC_API_AUDIENCE"),
  });
  const maxAge = Math.min(Math.max(60, Number(tokens.expires_in) || 3600), MAX_SESSION_SECONDS);
  const profile = profileFromClaims(payload as Record<string, unknown>, Math.floor(Date.now() / 1000) + maxAge);
  if (!profile.sub) throw new Error("Identity provider access token is missing a subject.");
  return { accessToken: tokens.access_token, refreshToken: tokens.refresh_token, maxAge, profile };
}

export async function revokeRefreshToken(refreshToken: string): Promise<void> {
  const config = await discovery();
  if (!config.revocation_endpoint) return;
  const params = new URLSearchParams({ token: refreshToken, token_type_hint: "refresh_token", client_id: required("OIDC_CLIENT_ID") });
  const clientSecret = process.env.OIDC_CLIENT_SECRET;
  if (clientSecret) params.set("client_secret", clientSecret);
  await fetch(config.revocation_endpoint, { method: "POST", headers: { "content-type": "application/x-www-form-urlencoded" }, body: params, cache: "no-store" });
}

export function sessionCookieOptions(maxAge: number) {
  return { httpOnly: true, secure: true, sameSite: "strict" as const, path: "/", maxAge, priority: "high" as const };
}

export function refreshCookieOptions(_maxAge: number) {
  return { ...sessionCookieOptions(30 * 24 * 60 * 60), sameSite: "strict" as const };
}

export function transactionCookieOptions() {
  // This temporary cookie must survive the identity provider's top-level GET
  // redirect back to our callback. The permanent session remains Strict.
  return { httpOnly: true, secure: true, sameSite: "lax" as const, path: "/", maxAge: TRANSACTION_TTL_SECONDS, priority: "high" as const };
}

export function serializeProfile(profile: SessionProfile): string {
  const body = Buffer.from(JSON.stringify(profile)).toString("base64url");
  return `${body}.${signed(body)}`;
}

export function parseProfile(value: string | undefined): SessionProfile | null {
  if (!value) return null;
  const [body, mac, ...extra] = value.split(".");
  if (!body || !mac || extra.length || !constantTimeEqual(mac, signed(body))) return null;
  try {
    const profile = JSON.parse(Buffer.from(body, "base64url").toString("utf8")) as SessionProfile;
    if (typeof profile.sub !== "string" || !profile.sub || (profile.role !== "member" && profile.role !== "ops") || profile.expiresAt < Date.now() / 1000) return null;
    return profile;
  } catch {
    return null;
  }
}
