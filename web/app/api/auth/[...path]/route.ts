import { createNeonAuth } from "@neon/auth/next/server";
import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

type Context = { params: Promise<{ path: string[] }> };
type Method = "GET" | "POST";

// Created per request so a build without Neon Auth settings still works.
function handle(method: Method) {
  return (request: NextRequest, context: Context) => {
    const baseUrl = process.env.NEON_AUTH_BASE_URL;
    const secret = process.env.NEON_AUTH_COOKIE_SECRET;
    if (!baseUrl || !secret) return NextResponse.json({ detail: "Not Found" }, { status: 404 });
    return createNeonAuth({ baseUrl, cookies: { secret } }).handler()[method](request, context);
  };
}

export const GET = handle("GET");
export const POST = handle("POST");
