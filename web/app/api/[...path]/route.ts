// Same-origin proxy to the FastAPI backend: no CORS in the browser, SSE passes through untouched.
const configuredBackend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
const BACKEND = new URL(configuredBackend);
const MAX_REQUEST_BYTES = 1_000_000;
const MAX_UPLOAD_BYTES = 4_300_000; // matches the API's document upload limit

function backendTarget(path: string[], search: string): URL {
  // Route params are segments, but encode them again before joining so a malicious
  // segment cannot alter the backend URL or escape the intended path.
  const target = new URL(BACKEND);
  target.pathname = `${BACKEND.pathname.replace(/\/$/, "")}/${path.map(encodeURIComponent).join("/")}`;
  target.search = search;
  return target;
}

function apiSessionCookie(raw: string | null): string | undefined {
  if (!raw) return undefined;
  const value = raw.split(";").map((part) => part.trim()).find((part) => part.startsWith(`${SESSION_COOKIE}=`));
  return value;
}

function cookieValue(raw: string | null, name: string): string | undefined {
  return raw?.split(";").map((part) => part.trim()).find((part) => part.startsWith(`${name}=`))?.slice(name.length + 1);
}

async function proxy(req: Request, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const url = new URL(req.url);
  // Cookie-backed sessions require a same-origin write path. Browsers send Origin
  // on cross-site unsafe requests, so reject them before proxying to the API.
  if (!["GET", "HEAD", "OPTIONS"].includes(req.method)) {
    const origin = req.headers.get("origin");
    if (origin) {
      const originUrl = new URL(origin);
      const forwardedProtocol = req.headers.get("x-forwarded-proto")?.split(",")[0].trim();
      const expectedProtocol = forwardedProtocol ?? url.protocol.slice(0, -1);
      const expectedHost = req.headers.get("host");
      if (originUrl.protocol.slice(0, -1) !== expectedProtocol || originUrl.host !== expectedHost) {
        return Response.json({ detail: "Cross-origin request rejected" }, { status: 403 });
      }
    }
  }
  const maxBytes = ["v1/health/documents/draft", "v1/media/transcriptions"].includes(path.join("/")) ? MAX_UPLOAD_BYTES : MAX_REQUEST_BYTES;
  const declaredLength = Number(req.headers.get("content-length") ?? "0");
  if (!Number.isFinite(declaredLength) || declaredLength > maxBytes) {
    return Response.json({ detail: "Request body is too large" }, { status: 413 });
  }
  const body = req.method === "GET" || req.method === "DELETE" ? undefined : await req.arrayBuffer();
  if (body && body.byteLength > maxBytes) {
    return Response.json({ detail: "Request body is too large" }, { status: 413 });
  }
  const target = backendTarget(path, url.search);
  // Forward only the API session cookie, never unrelated browser or OIDC
  // transaction cookies. Browser JavaScript cannot read this HttpOnly value.
  const headers: Record<string, string> = { "content-type": req.headers.get("content-type") ?? "application/json" };
  // x-forwarded-for: the API believes it only if this server is in its trusted proxy range.
  for (const h of ["authorization", "x-request-id", "x-forwarded-for", "x-ops-key"]) {
    const v = req.headers.get(h);
    if (v) headers[h] = v;
  }
  const cookieHeader = req.headers.get("cookie");
  const sessionCookie = apiSessionCookie(cookieHeader);
  if (sessionCookie) headers.cookie = sessionCookie;
  const init: RequestInit = {
    method: req.method,
    headers,
    body,
    cache: "no-store",
    signal: req.signal,
  };
  try {
    let res = await fetch(target, init);
    let rotated: Awaited<ReturnType<typeof refreshAccessToken>> | undefined;
    const refreshToken = cookieValue(cookieHeader, REFRESH_COOKIE);
    if (res.status === 401 && refreshToken) {
      try {
        rotated = await refreshAccessToken(decodeURIComponent(refreshToken));
        headers.authorization = `Bearer ${rotated.accessToken}`;
        delete headers.cookie;
        res = await fetch(target, { ...init, headers });
      } catch {
        rotated = undefined;
      }
    }
    const response = new NextResponse(res.body, {
      status: res.status,
      headers: {
        "content-type": res.headers.get("content-type") ?? "application/json",
        "cache-control": "no-cache",
        ...Object.fromEntries(
          ["retry-after", "x-next-cursor", "x-reauth-required"]
            .filter((name) => res.headers.get(name))
            .map((name) => [name, res.headers.get(name)!]),
        ),
      },
    });
    if (rotated) {
      response.cookies.set(SESSION_COOKIE, rotated.accessToken, sessionCookieOptions(rotated.maxAge));
      response.cookies.set(PROFILE_COOKIE, serializeProfile(rotated.profile), sessionCookieOptions(rotated.maxAge));
      if (rotated.refreshToken) response.cookies.set(REFRESH_COOKIE, rotated.refreshToken, refreshCookieOptions(rotated.maxAge));
    }
    return response;
  } catch {
    return Response.json({ detail: "Sahay’s service is unavailable. Please try again shortly. In an emergency, call 112." }, { status: 502 });
  }
}

export const GET = proxy;
export const POST = proxy;
export const DELETE = proxy;
export const dynamic = "force-dynamic";
export const maxDuration = 60;
import { NextResponse } from "next/server";
import { PROFILE_COOKIE, REFRESH_COOKIE, refreshAccessToken, refreshCookieOptions, serializeProfile, SESSION_COOKIE, sessionCookieOptions } from "@/lib/oidc";
