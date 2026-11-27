import { NextRequest, NextResponse } from "next/server";
import { PROFILE_COOKIE, redirectUri, SESSION_COOKIE, TRANSACTION_COOKIE } from "@/lib/oidc";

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
  const response = NextResponse.json({ ok: true });
  response.headers.set("Cache-Control", "no-store");
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete(PROFILE_COOKIE);
  response.cookies.delete(TRANSACTION_COOKIE);
  return response;
}
