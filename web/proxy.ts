import { NextRequest, NextResponse } from "next/server";
import { frameAncestors, liveDestination, widgetKey } from "@/lib/live";

const live = process.env.NEXT_PUBLIC_PLATFORM_LIVE === "true";

// scripts/showcase.sh only: its made-up hospital website has a local address, which a client can never save.
const showcaseSite = process.env.NODE_ENV === "development" ? process.env.SHOWCASE_SITE : undefined;

const API = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

/** Only the website chat may stand inside another page, and only on the websites that the client saved. */
async function ancestors(request: NextRequest): Promise<string> {
  const key = widgetKey(request.nextUrl.pathname);
  if (!key) return frameAncestors([]);
  const from = request.headers.get("x-forwarded-for");
  try {
    const found = await fetch(`${API.replace(/\/$/, "")}/v1/widget/${key}`, { cache: "no-store", signal: AbortSignal.timeout(8000), headers: from ? { "x-forwarded-for": from } : {} });
    const saved = frameAncestors(found.ok ? ((await found.json()) as { origins?: unknown }).origins : []);
    return found.ok && showcaseSite ? `${saved} ${showcaseSite}` : saved;
  } catch (e) {
    console.error("The websites of a chat could not be read:", e instanceof Error ? e.name : "unknown"); // the page then opens nowhere
    return frameAncestors([]);
  }
}

export async function proxy(request: NextRequest) {
  const elsewhere = live ? liveDestination(request.nextUrl.pathname) : null;
  if (elsewhere) {
    const url = request.nextUrl.clone();
    url.pathname = elsewhere; // keeps ?auth_error=, so the workspace can say that sign-in failed
    return NextResponse.redirect(url);
  }
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const isDev = process.env.NODE_ENV === "development";
  const policy = [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${isDev ? " 'unsafe-eval'" : ""}`,
    isDev ? "style-src-elem 'self' 'unsafe-inline'" : `style-src-elem 'self' 'nonce-${nonce}'`,
    "style-src-attr 'unsafe-inline'",
    "img-src 'self' data: https:",
    "font-src 'self'",
    "connect-src 'self'",
    "manifest-src 'self'",
    "worker-src 'self'",  // the offline worker; 'strict-dynamic' above would otherwise block it
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    await ancestors(request),
    "upgrade-insecure-requests",
  ].join("; ");
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", policy);
  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

export const config = {
  matcher: [
    "/widget/:key",
    {
      source: "/((?!api|_next/static|_next/image|favicon.ico).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
