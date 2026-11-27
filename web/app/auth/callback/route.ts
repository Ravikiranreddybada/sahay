import { NextRequest, NextResponse } from "next/server";
import { constantTimeEqual, exchangeCode, parseTransaction, PROFILE_COOKIE, serializeProfile, SESSION_COOKIE, sessionCookieOptions, TRANSACTION_COOKIE } from "@/lib/oidc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function errorResponse(request: NextRequest, detail: string) {
  const response = NextResponse.redirect(new URL(`/?auth_error=${encodeURIComponent(detail)}`, request.url));
  response.headers.set("Cache-Control", "no-store");
  response.cookies.delete(TRANSACTION_COOKIE);
  return response;
}

export async function GET(request: NextRequest) {
  const providerError = request.nextUrl.searchParams.get("error");
  const code = request.nextUrl.searchParams.get("code");
  const state = request.nextUrl.searchParams.get("state");
  const transaction = parseTransaction(request.cookies.get(TRANSACTION_COOKIE)?.value);
  if (providerError || !code || !state || !transaction || !constantTimeEqual(state, transaction.state)) {
    return errorResponse(request, "signin_failed");
  }
  try {
    const { accessToken, maxAge, profile } = await exchangeCode(code, transaction);
    const response = NextResponse.redirect(new URL(transaction.returnTo, request.url));
    response.headers.set("Cache-Control", "no-store");
    response.cookies.set(SESSION_COOKIE, accessToken, sessionCookieOptions(maxAge));
    response.cookies.set(PROFILE_COOKIE, serializeProfile(profile), sessionCookieOptions(maxAge));
    response.cookies.delete(TRANSACTION_COOKIE);
    return response;
  } catch {
    return errorResponse(request, "signin_failed");
  }
}
