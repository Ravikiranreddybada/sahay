import { describe, expect, it } from "vitest";
import { ORGS } from "@/lib/orgs";
import { moved, sameTemplate, toggled } from "@/lib/reports";
import { stopIn, walkFor } from "@/lib/walk";

describe("report choices", () => {
  it("moves a section and stops at each end", () => {
    expect(moved(["a", "b", "c"], "c", -1)).toEqual(["a", "c", "b"]);
    expect(moved(["a", "b", "c"], "a", 1)).toEqual(["b", "a", "c"]);
    expect(moved(["a", "b"], "a", -1)).toEqual(["a", "b"]);
    expect(moved(["a", "b"], "b", 1)).toEqual(["a", "b"]);
    expect(moved(["a"], "x", 1)).toEqual(["a"]);
  });
  it("adds a section at the end and removes it", () => {
    expect(toggled(["a"], "b")).toEqual(["a", "b"]);
    expect(toggled(["a", "b"], "a")).toEqual(["b"]);
  });
  it("sees a change of order", () => {
    const t = { sections: ["a", "b"], language: "en", reader: "patient" } as const;
    expect(sameTemplate({ ...t, sections: ["a", "b"] }, { ...t, sections: ["a", "b"] })).toBe(true);
    expect(sameTemplate({ ...t, sections: ["a", "b"] }, { ...t, sections: ["b", "a"] })).toBe(false);
  });
});

describe("the guided demo", () => {
  it("has five stops for each organisation, and each stop names that organisation", () => {
    for (const o of ORGS) {
      const stops = walkFor(o.id);
      expect(stops.map((x) => x.title).slice(2)).toEqual(["Report", "Connections", "Analytics"]);
      stops.forEach((x, i) => { expect(x.href).toContain(`org=${o.id}`); expect(x.href).toContain(`walk=${i + 1}`); });
    }
  });
  it("ignores a stop that does not exist", () => {
    const stops = walkFor("sunrise");
    expect([undefined, "", "0", "6", "x", "1.5"].map((v) => stopIn(v, stops))).toEqual(Array(6).fill(null));
    expect(stopIn("3", stops)).toBe(3);
  });
});
