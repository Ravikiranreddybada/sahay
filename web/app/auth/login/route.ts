import { NextRequest, NextResponse } from "next/server";
import { beginTransaction, discovery, redirectUri, serializeTransaction, TRANSACTION_COOKIE, transactionCookieOptions } from "@/lib/oidc";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

// A demo build (NEXT_PUBLIC_DEMO_AUTH=true) signs in by picking a synthetic persona in the
// app. Without an identity provider, "Log in" opens the demo log-in page instead of a 503 error.
const demoAuthEnabled = process.env.NEXT_PUBLIC_DEMO_AUTH === "true";

export async function GET(request: NextRequest) {
  if (demoAuthEnabled && !process.env.OIDC_ISSUER) {
    const response = NextResponse.redirect(new URL("/login", request.url));
    response.headers.set("Cache-Control", "no-store");
    return response;
  }
  try {
    const { transaction, challenge } = beginTransaction(request.nextUrl.searchParams.get("next"));
    const provider = await discovery();
    const authorize = new URL(provider.authorization_endpoint);
    const params = new URLSearchParams({
      response_type: "code",
      client_id: process.env.OIDC_CLIENT_ID!,
      redirect_uri: redirectUri(),
      scope: process.env.OIDC_SCOPES ?? "openid profile email offline_access",
      state: transaction.state,
      nonce: transaction.nonce,
      code_challenge: challenge,
      code_challenge_method: "S256",
    });
    // Provider-specific assurance policy can request step-up authentication;
    // the callback still enforces the API's signed `amr` claim for ops roles.
    if (process.env.OIDC_ACR_VALUES) params.set("acr_values", process.env.OIDC_ACR_VALUES);
    // Erasure needs proof of a recent sign-in: ask the provider to authenticate again, which
    // also makes it report `auth_time`.
    if (request.nextUrl.searchParams.get("reauth") === "1") {
      params.set("prompt", "login");
      params.set("max_age", "0");
    }
    authorize.search = params.toString();
    const response = NextResponse.redirect(authorize);
    response.headers.set("Cache-Control", "no-store");
    response.cookies.set(TRANSACTION_COOKIE, serializeTransaction(transaction), transactionCookieOptions());
    return response;
  } catch {
    return NextResponse.json({ detail: "Sign-in is not configured." }, { status: 503 });
  }
}
