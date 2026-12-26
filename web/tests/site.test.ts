import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { aroundList, readAnswer, sourceName } from "@/lib/answer";
import { ACCENTS, AGENTS, demoLink, ORGS, orgById } from "@/lib/orgs";
import { askSahay, LAUNCHER_ID, takeEarly } from "@/components/site/TryButton";
import { AGENT_PAGES, FEATURES, NAV, SCENARIOS } from "@/lib/site";

const catalog = readFileSync(resolve(__dirname, "../../backend/sahay/tenancy/catalog.py"), "utf8");

describe("demo organisations", () => {
  it("say the same as the backend catalogue", () => {
    for (const o of ORGS) for (const text of [o.id, o.name, o.city, o.tagline, o.greeting, ...o.prompts]) expect(catalog).toContain(`"${text}"`);
    for (const a of AGENTS) for (const text of [a.id, a.name, a.summary]) expect(catalog).toContain(`"${text}"`);
    for (const [name, hex] of Object.entries(ACCENTS)) expect(catalog).toContain(`"${name}": "${hex}"`);
    expect(catalog.match(/^ {4}Org\("/gm)).toHaveLength(ORGS.length);
  });

  it("run the same agents as the backend", () => {
    for (const o of ORGS) {
      const on = o.agents.filter((a) => a.enabled && !a.locked).map((a) => `"${a.id}"`).join(", ");
      expect(catalog.slice(catalog.indexOf(`Org("${o.id}"`))).toContain(`(${on}`);
    }
  });

  it("fall back to the first organisation for an unknown id", () => {
    expect(orgById("nobody").id).toBe("sunrise");
    expect(demoLink("sunrise", "a & b")).toBe("/demo?org=sunrise&q=a%20%26%20b");
  });
});

describe("answers", () => {
  it("replaces source marks with names", () => {
    const { paragraphs, sources } = readAnswer("Open at 11 [sunrise_visiting#visiting-hours]. Paid [tool:get_claim_status].\n\nBye [medlineplus_high_blood_pressure#overview-1]");
    expect(paragraphs).toEqual(["Open at 11. Paid.", "Bye"]);
    expect(sources).toEqual(["Visiting hours", "Claim records", "MedlinePlus: high blood pressure"]);
    expect(sourceName("tool:get_member_profile")).toBe("Your records");
  });

  it("hides the mark of a document that a client added", () => {
    expect(readAnswer("From 16:00 to 18:30. [doc-e0bb3adb694a#visiting-hours]")).toEqual({ paragraphs: ["From 16:00 to 18:30."], sources: ["Visiting hours"] });
  });

  it("leaves out the lines that the cards show", () => {
    const { before, after } = aroundList(["Open times:", "- Dr. Rao, Sat 26 Dec, 10:00, in clinic, ₹900 (S-201)", "- Bring your card", "Which one?"]);
    expect([...before, ...after]).toEqual(["Open times:", "- Bring your card", "Which one?"]);
  });
});

describe("site content", () => {
  it("links scenarios and agents to a real organisation that runs the agent", () => {
    for (const s of SCENARIOS) expect(orgById(s.org).agents.find((a) => a.id === s.agent)?.enabled).toBe(true);
    for (const a of AGENT_PAGES) expect(AGENTS.some((x) => x.id === a.id)).toBe(true);
    expect(new Set(NAV.flatMap((n) => n.items ?? [n]).map((l) => l.href)).size).toBeGreaterThan(8);
    expect(FEATURES.every((f) => f.works.length > 0)).toBe(true);
  });
});

describe("organisation sessions", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("ask for the organisation and keep each session apart", async () => {
    const bodies: { persona: string; org?: string }[] = [];
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      if (!url.endsWith("dev-login")) return Response.json({ auth: new Headers(init.headers).get("authorization") });
      const body = JSON.parse(String(init.body));
      bodies.push(body);
      return Response.json({ token: `${body.persona}-${body.org ?? "none"}`, role: "member", sub: "x" });
    }));
    const { getJSON, inOrg } = await import("@/lib/api");
    expect(await getJSON("v1/org", inOrg("U1001", "sunrise"))).toEqual({ auth: "Bearer U1001-sunrise" });
    expect(await getJSON("v1/org", inOrg("U1001", "bluebell"))).toEqual({ auth: "Bearer U1001-bluebell" });
    expect(await getJSON("v1/me", "U1001")).toEqual({ auth: "Bearer U1001-none" });
    expect(bodies.map((b) => b.org)).toEqual(["sunrise", "bluebell", undefined]);
  });
});

describe("Try product, pressed while the page is loading", () => {
  const opener = {} as HTMLElement;
  const page = (heard: boolean, launcher: boolean) => {
    vi.stubGlobal("window", { dispatchEvent: () => !heard });
    vi.stubGlobal("document", { getElementById: (id: string) => (launcher && id === LAUNCHER_ID ? {} : null) });
  };
  afterEach(() => vi.unstubAllGlobals());

  it("waits for the panel, which takes it once", () => {
    page(false, true);
    expect(askSahay(opener, "Visiting hours?")).toBe(true);
    expect(takeEarly()).toEqual({ opener, question: "Visiting hours?" });
    expect(takeEarly()).toBeNull();
  });
  it("stays a normal link on a page with no panel", () => {
    page(false, false);
    expect(askSahay(opener)).toBe(false);
    expect(takeEarly()).toBeNull();
  });
  it("keeps nothing when the panel heard it", () => {
    page(true, true);
    expect(askSahay(opener)).toBe(true);
    expect(takeEarly()).toBeNull();
  });
});
