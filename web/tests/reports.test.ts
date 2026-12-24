import { describe, expect, it } from "vitest";
import { ORGS } from "@/lib/orgs";
import { keyFrom } from "@/lib/keyfile";
import { fitted } from "@/lib/logo";
import { ageOn, cssText, moved, sameTemplate, toggled } from "@/lib/reports";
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

describe("the standard report format", () => {
  it("counts full years only", () => {
    expect(ageOn("1960-02-03", "2026-02-02")).toBe(65);
    expect(ageOn("1960-02-03", "2026-02-03")).toBe(66);
    expect(ageOn("1960", "2026-02-03")).toBeNull();
    expect(ageOn("", "2026-02-03")).toBeNull();
  });

  it("keeps any name inside its own CSS string", () => {
    expect(cssText('A"; } @import')).toBe('"A\\22 \\3b  \\7d  \\40 import"');
    expect(cssText("a\\b\n")).toBe('"a\\5c b\\a "');
  });

  it("makes a logo smaller, never larger", () => {
    expect(fitted(960, 192)).toEqual({ width: 480, height: 96 });
    expect(fitted(100, 50)).toEqual({ width: 100, height: 50 });
  });
});

describe("a key file", () => {
  const read = (text: string) => keyFrom(text.length, text);
  it("gives a plain key, a named key and a PEM block", () => {
    expect(read("abc-123\n").key).toBe("abc-123");
    expect(read('# note\nexport GEMINI_API_KEY="abc-123"\n').key).toBe("abc-123");
    const pem = "-----BEGIN PRIVATE KEY-----\nAAAA\n-----END PRIVATE KEY-----";
    expect(read(`Bag\n${pem}\n`).key).toBe(pem);
  });
  it("keeps a key that ends with an equals sign", () => expect([read("abc+/123==").key, read("QUJD==").key]).toEqual(["abc+/123==", "QUJD=="]));
  it("refuses a file with no key, two keys or too much text", () => {
    for (const text of ["", "one\ntwo", "two words", "x".repeat(8001)]) expect(read(text)).toMatchObject({ key: "" });
  });
});
