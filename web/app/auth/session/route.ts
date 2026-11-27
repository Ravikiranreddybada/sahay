import { NextRequest, NextResponse } from "next/server";
import { parseProfile, PROFILE_COOKIE, SESSION_COOKIE } from "@/lib/oidc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

/** Returns only verified, non-secret display state; the access token never leaves HttpOnly cookies. */
export async function GET(request: NextRequest) {
  const profile = request.cookies.has(SESSION_COOKIE) ? parseProfile(request.cookies.get(PROFILE_COOKIE)?.value) : null;
  const response = NextResponse.json(profile ? { authenticated: true, sub: profile.sub, role: profile.role } : { authenticated: false });
  response.headers.set("Cache-Control", "no-store");
  return response;
}
