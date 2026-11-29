import { NextRequest, NextResponse } from "next/server";
import { discovery, ID_TOKEN_COOKIE, PROFILE_COOKIE, REFRESH_COOKIE, redirectUri, revokeRefreshToken, SESSION_COOKIE, TRANSACTION_COOKIE } from "@/lib/oidc";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const origin = request.headers.get("origin");
  // Compare against the registered callback origin, not a proxy-controlled Host
  // header. This route is only used in the configured production OIDC flow.
  try {
    if (!origin || origin !== new URL(redirectUri()).origin) return NextResponse.json({ detail: "Invalid request origin." }, { status: 403 });
  } catch {
    return NextResponse.json({ detail: "Sign-in is not configured." }, { status: 503 });
  }
  const accessToken = request.cookies.get(SESSION_COOKIE)?.value;
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
  if (accessToken) {
    try {
      const target = new URL("/v1/auth/logout", process.env.BACKEND_URL ?? "http://127.0.0.1:8000");
      await fetch(target, { method: "POST", headers: { authorization: `Bearer ${accessToken}` }, cache: "no-store" });
    } catch {
      // Clear local credentials even if the backend is unavailable; runtime logout proof remains external.
    }
  }
  if (refreshToken) {
    try { await revokeRefreshToken(refreshToken); } catch { /* local credentials are still cleared below */ }
  }
  let logoutUrl: string | null = null;
  try {
    const provider = await discovery();
    if (provider.end_session_endpoint) {
      const url = new URL(provider.end_session_endpoint);
      const idToken = request.cookies.get(ID_TOKEN_COOKIE)?.value;
      if (idToken) url.searchParams.set("id_token_hint", idToken);
      url.searchParams.set("post_logout_redirect_uri", new URL("/", redirectUri()).toString());
      url.searchParams.set("client_id", process.env.OIDC_CLIENT_ID ?? "");
      logoutUrl = url.toString();
    }
  } catch {
    logoutUrl = null;
  }
  const response = NextResponse.json({ ok: true, logout_url: logoutUrl });
  response.headers.set("Cache-Control", "no-store");
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete(PROFILE_COOKIE);
  response.cookies.delete(REFRESH_COOKIE);
  response.cookies.delete(ID_TOKEN_COOKIE);
  response.cookies.delete(TRANSACTION_COOKIE);
  return response;
}
