import { NextRequest, NextResponse } from "next/server";
import { PROFILE_COOKIE, REFRESH_COOKIE, refreshAccessToken, refreshCookieOptions, serializeProfile, SESSION_COOKIE, sessionCookieOptions } from "@/lib/oidc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function POST(request: NextRequest) {
  const origin = request.headers.get("origin");
  try {
    if (!origin || origin !== new URL(process.env.OIDC_REDIRECT_URI!).origin) return NextResponse.json({ detail: "Invalid request origin." }, { status: 403 });
    const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value;
    if (!refreshToken) return NextResponse.json({ detail: "Refresh session unavailable." }, { status: 401 });
    const session = await refreshAccessToken(refreshToken);
    const response = NextResponse.json({ ok: true }, { headers: { "Cache-Control": "no-store" } });
    response.cookies.set(SESSION_COOKIE, session.accessToken, sessionCookieOptions(session.maxAge));
    response.cookies.set(PROFILE_COOKIE, serializeProfile(session.profile), sessionCookieOptions(session.maxAge));
    if (session.refreshToken) response.cookies.set(REFRESH_COOKIE, session.refreshToken, refreshCookieOptions(session.maxAge));
    return response;
  } catch {
    return NextResponse.json({ detail: "Session refresh failed." }, { status: 401, headers: { "Cache-Control": "no-store" } });
  }
}
