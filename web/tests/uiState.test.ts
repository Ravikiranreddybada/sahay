import { describe, expect, test } from "vitest";
import { lookedUp } from "../components/Sources";
import { readable, readableDate } from "../lib/format";
import { withParam } from "../lib/urlState";
import en from "../messages/en.json";
import hi from "../messages/hi.json";
import hinglish from "../messages/hinglish.json";

describe("withParam", () => {
  test("adds, replaces and removes one value and keeps the rest", () => {
    expect(withParam("https://x.test/console?org=sunrise", "view", "brand")).toBe("/console?org=sunrise&view=brand");
    expect(withParam("https://x.test/console?view=brand#a", "view", "agents")).toBe("/console?view=agents#a");
    expect(withParam("https://x.test/app?view=health", "view", null)).toBe("/app");
  });
});

describe("readable", () => {
  test("writes a stored date for a person", () => { expect(readableDate("2026-12-05")).toBe("5 Dec 2026"); });
  test("changes the dates and arrows inside a sentence", () => {
    expect(readable("5.9 -> 6.1 % between 2026-06-08 and 2026-12-05")).toBe("5.9 → 6.1 % between 8 Jun 2026 and 5 Dec 2026");
  });
  test("leaves other text as it is", () => { expect(readable("ORD-1042")).toBe("ORD-1042"); });
});

test("lookedUp names what a record tool was asked for, and nothing else", () => {
  const tool = { tool: "get_order_status", ok: true, args: { order_id: "ORD-1042", when: "2026-12-05", deep: { a: 1 } } } as unknown as Parameters<typeof lookedUp>[0];
  expect(lookedUp(tool)).toBe("ORD-1042 · 5 Dec 2026");
  expect(lookedUp(undefined)).toBe("");
});

test("each language has the same words as English", () => {
  const keys = (x: object, at = ""): string[] => Object.entries(x).flatMap(([k, v]) => (v && typeof v === "object" && !Array.isArray(v) ? keys(v, `${at}${k}.`) : [`${at}${k}`])).sort();
  expect(keys(hi)).toEqual(keys(en));
  expect(keys(hinglish)).toEqual(keys(en));
});
