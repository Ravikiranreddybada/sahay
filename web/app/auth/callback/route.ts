import { NextRequest, NextResponse } from "next/server";
import { constantTimeEqual, exchangeCode, ID_TOKEN_COOKIE, parseTransaction, PROFILE_COOKIE, REFRESH_COOKIE, refreshCookieOptions, serializeProfile, SESSION_COOKIE, sessionCookieOptions, TRANSACTION_COOKIE } from "@/lib/oidc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

function errorResponse(request: NextRequest, detail: string) {
  const response = NextResponse.redirect(new URL(`/app?auth_error=${encodeURIComponent(detail)}`, request.url));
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
    const { accessToken, idToken, refreshToken, maxAge, profile } = await exchangeCode(code, transaction);
    const response = NextResponse.redirect(new URL(transaction.returnTo, request.url));
    response.headers.set("Cache-Control", "no-store");
    response.cookies.set(SESSION_COOKIE, accessToken, sessionCookieOptions(maxAge));
    response.cookies.set(PROFILE_COOKIE, serializeProfile(profile), sessionCookieOptions(maxAge));
    response.cookies.set(ID_TOKEN_COOKIE, idToken, sessionCookieOptions(maxAge));
    if (refreshToken) response.cookies.set(REFRESH_COOKIE, refreshToken, refreshCookieOptions(maxAge));
    response.cookies.delete(TRANSACTION_COOKIE);
    return response;
  } catch {
    return errorResponse(request, "signin_failed");
  }
}
