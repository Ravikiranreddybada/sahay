import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, expect, test, vi } from "vitest";
import { SLOW_AFTER_MS, wakeServer } from "@/lib/wake";

afterEach(() => { vi.useRealTimers(); });

test("says that the server is slow only while it has not answered", async () => {
  vi.useFakeTimers();
  let answer!: () => void;
  const fetcher = vi.fn(() => new Promise<Response>((done) => { answer = () => done(new Response("ok")); }));
  const seen: boolean[] = [];

  const waking = wakeServer((slow) => seen.push(slow), fetcher);
  expect(fetcher).toHaveBeenCalledWith("/api/healthz", { cache: "no-store" });
  await vi.advanceTimersByTimeAsync(SLOW_AFTER_MS);
  expect(seen).toEqual([true]);
  answer();
  await waking;
  expect(seen).toEqual([true, false]);
});

test("a failed wake-up call is silent", async () => {
  const seen: boolean[] = [];
  await wakeServer((slow) => seen.push(slow), () => Promise.reject(new Error("down")));
  expect(seen).toEqual([false]);
});

test("the login page wakes the server when it opens", () => {
  expect(readFileSync(resolve(__dirname, "../components/auth/AuthForm.tsx"), "utf8")).toContain("wakeServer(setWaking)");
});
