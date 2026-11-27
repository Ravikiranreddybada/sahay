// Same-origin proxy to the FastAPI backend: no CORS in the browser, SSE passes through untouched.
const configuredBackend = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";
const BACKEND = new URL(configuredBackend);
const MAX_REQUEST_BYTES = 1_000_000;
const SESSION_COOKIE = "__Host-sahay-session";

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

async function proxy(req: Request, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const url = new URL(req.url);
  // Cookie-backed sessions require a same-origin write path. Browsers send Origin
  // on cross-site unsafe requests, so reject them before proxying to the API.
  if (!["GET", "HEAD", "OPTIONS"].includes(req.method)) {
    const origin = req.headers.get("origin");
    if (origin && origin !== url.origin) {
      return Response.json({ detail: "Cross-origin request rejected" }, { status: 403 });
    }
  }
  const declaredLength = Number(req.headers.get("content-length") ?? "0");
  if (!Number.isFinite(declaredLength) || declaredLength > MAX_REQUEST_BYTES) {
    return Response.json({ detail: "Request body is too large" }, { status: 413 });
  }
  const body = req.method === "GET" || req.method === "DELETE" ? undefined : await req.text();
  if (body && new TextEncoder().encode(body).byteLength > MAX_REQUEST_BYTES) {
    return Response.json({ detail: "Request body is too large" }, { status: 413 });
  }
  const target = backendTarget(path, url.search);
  // Forward only the API session cookie, never unrelated browser or OIDC
  // transaction cookies. Browser JavaScript cannot read this HttpOnly value.
  const headers: Record<string, string> = { "content-type": req.headers.get("content-type") ?? "application/json" };
  for (const h of ["authorization", "x-request-id"]) {
    const v = req.headers.get(h);
    if (v) headers[h] = v;
  }
  const sessionCookie = apiSessionCookie(req.headers.get("cookie"));
  if (sessionCookie) headers.cookie = sessionCookie;
  const init: RequestInit = {
    method: req.method,
    headers,
    body,
    cache: "no-store",
  };
  try {
    const res = await fetch(target, init);
    return new Response(res.body, {
      status: res.status,
      headers: {
        "content-type": res.headers.get("content-type") ?? "application/json",
        "cache-control": "no-cache",
        ...(res.headers.get("retry-after") ? { "retry-after": res.headers.get("retry-after")! } : {}),
      },
    });
  } catch {
    return Response.json({ detail: "Backend is not reachable. Start it with: uvicorn sahay.main:app --port 8000" }, { status: 502 });
  }
}

export const GET = proxy;
export const POST = proxy;
export const DELETE = proxy;
export const dynamic = "force-dynamic";
export const maxDuration = 60;
