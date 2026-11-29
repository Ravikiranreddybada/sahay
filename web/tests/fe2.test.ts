import { describe, expect, it } from "vitest";
import { parseSSEEvents } from "@/lib/stream";
import { scorecardSummary } from "@/lib/scorecard";
import { canConfirm } from "@/lib/confirm";

const result = (overrides: Record<string, unknown> = {}) => ({
  status: "needs_confirmation" as const,
  pending_action: { type: "confirm" as const, tool: "cancel_order", args: {}, summary: "Cancel order" },
  ...overrides,
});

describe("SSE parser", () => {
  it("test_fe2_parses one node event", () => expect(parseSSEEvents(["data: {\"type\":\"node\",\"node\":\"classify\"}\n\n"])).toEqual([{ type: "node", node: "classify" }]));
  it("test_fe2_parses multiple events in one chunk", () => expect(parseSSEEvents(["data: {\"type\":\"node\",\"node\":\"a\"}\n\ndata: {\"type\":\"final\",\"result\":{}}\n\n"]).map(x => x.type)).toEqual(["node", "final"]));
  it("test_fe2_joins a fragmented event", () => expect(parseSSEEvents(["data: {\"type\":", "\"node\",\"node\":\"x\"}\n\n"])[0].node).toBe("x"));
  it("test_fe2_ignores comments", () => expect(parseSSEEvents([": heartbeat\n\n"])).toEqual([]));
  it("test_fe2_ignores events without data", () => expect(parseSSEEvents(["event: ping\n\n"])).toEqual([]));
  it("test_fe2_ignores malformed JSON without losing following events", () => expect(parseSSEEvents(["data: no\n\ndata: {\"type\":\"node\",\"node\":\"ok\"}\n\n"])).toHaveLength(1));
});

describe("scorecard summary", () => {
  it("test_fe2_counts all passing checks", () => expect(scorecardSummary({ a: true, b: true })).toEqual({ passed: 2, total: 2 }));
  it("test_fe2_counts failed checks", () => expect(scorecardSummary({ a: true, b: false })).toEqual({ passed: 1, total: 2 }));
  it("test_fe2_handles an empty scorecard", () => expect(scorecardSummary({})).toEqual({ passed: 0, total: 0 }));
});

describe("confirmation card", () => {
  it("test_fe2_allows explicit pending confirmation", () => expect(canConfirm(result())).toBe(true));
  it("test_fe2_does not allow answered turns", () => expect(canConfirm(result({ status: "answered" }))).toBe(false));
  it("test_fe2_does not allow a missing pending action", () => expect(canConfirm(result({ pending_action: null }))).toBe(false));
});
