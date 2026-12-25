import { describe, expect, it } from "vitest";
import { ORGS, type Org } from "@/lib/orgs";
import { attention } from "@/lib/labs";
import { frameAncestors, liveDestination, widgetKey } from "@/lib/live";
import { actionLines, blankForm, change, consoleAs, dayText, joinLink, missingField, originList, readAppReturn, readJoinToken, reasonText, savedKey, viewsFor, webhookText, widgetCode, WORKSPACE, type Option } from "@/lib/workspace";

const fhir: Option = {
  id: "fhir", name: "Hospital", what: "", sign_in: "signed_token", state: "ready", note: "", key_optional: false, models: [], secret_name: "Private key (PEM)",
  fields: [{ id: "base_url", label: "FHIR address", hint: "", choices: [] }, { id: "scopes", label: "Permission style", hint: "", choices: [{ id: "v2", name: "v2" }, { id: "v1", name: "v1" }] }],
};
const ai: Option = { ...fhir, id: "gemini", sign_in: "api_key", models: ["small", "large"], fields: [], secret_name: "Key" };

describe("who sees which page", () => {
  it("gives keys and people to an owner, and only daily work to staff", () => {
    expect(viewsFor("owner")).toEqual(expect.arrayContaining(["connections", "people", "usage", "documents", "patients"]));
    expect(viewsFor("staff")).toEqual(["setup", "documents", "patients", "reports", "requests", "apps", "analytics", "orgreport"]);
  });
  it("shows nothing for a patient or an unknown role", () => {
    expect(viewsFor("patient")).toEqual([]);
    expect(viewsFor(undefined)).toEqual([]);
    expect(viewsFor("toString")).toEqual([]);
  });
});

describe("a care request", () => {
  it("shows its reason in words", () => {
    expect(reasonText("emergency:cardiac")).toBe("Emergency: cardiac");
    expect(reasonText("asked_for_a_person")).toBe("Asked for a person");
  });
});

describe("a staff app", () => {
  it("shows every argument of a prepared message, also one it does not know", () => {
    expect(actionLines({ to: ["a@x.in", "b@x.in"], attendees: [{ email: "c@x.in" }], strange: true })).toEqual([
      ["To", "a@x.in, b@x.in"], ["Guests (they get an invitation)", "c@x.in"], ["strange", "true"]]);
  });
  it("reads the return address only when the app agreed", () => {
    expect(readAppReturn("?code=abcd&state=s1&scope=x")).toEqual({ code: "abcd", state: "s1" });
    expect(readAppReturn("?error=access_denied&state=s1")).toBeNull();
    expect(readAppReturn("?error=x&code=abcd&state=s1")).toBeNull();
  });
  it("has a page that works on a live deployment", () => { expect(liveDestination("/connected")).toBeNull(); });
});

describe("a work report", () => {
  it("compares with the period before and says when there is none", () => {
    expect(change(5, 3, "week")).toBe("2 more than the week before");
    expect(change(0, 3, "month")).toBe("3 fewer than the month before");
    expect(change(3, 3, "week")).toBe("same as the week before");
    expect(change(3, undefined, "week")).toBe("no numbers for the week before");
  });
  it("shows a day that does not move with the clock", () => { expect(dayText("2026-12-21")).toBe("21 Dec 2026"); });
});

describe("a saved key", () => {
  it("is never called missing when it has no visible ending", () => {
    expect(savedKey({ last4: "", has_key: true })).toBe("The key is saved.");
    expect(savedKey({ last4: "ab12", has_key: true })).toBe("Key ends in ab12.");
    expect(savedKey({ last4: "", has_key: false })).toBe("No key.");
  });
});

describe("an invitation link", () => {
  const token = "a".repeat(43);
  it("keeps the token after the #, where no server sees it", () => {
    expect(new URL(joinLink("https://x.example", token)).search).toBe("");
    expect(readJoinToken(new URL(joinLink("https://x.example", token)).hash)).toBe(token);
  });
  it("refuses something that is not a token", () => {
    for (const bad of ["", "#", "#short", `#${"a".repeat(101)}`, "#<script>alert(1)</script>aaaa"]) expect(readJoinToken(bad)).toBeNull();
  });
});

describe("the connect form", () => {
  it("starts with the first choice of each list", () => {
    expect(blankForm(fhir)).toEqual({ base_url: "", scopes: "v2" });
    expect(blankForm(ai)).toEqual({ fast: "small", smart: "small" });
  });
  it("names the first empty field, and the key last", () => {
    expect(missingField(fhir, blankForm(fhir), "")).toBe("FHIR address");
    expect(missingField(fhir, { base_url: "https://x", scopes: "v2" }, " ")).toBe("Private key (PEM)");
    expect(missingField(fhir, { base_url: "https://x", scopes: "v2" }, "k")).toBeNull();
    expect(missingField({ ...ai, key_optional: true }, blankForm(ai), "")).toBeNull();
  });
});

describe("which session a console uses", () => {
  it("never uses a demo session for a live client", () => {
    expect(consoleAs({ ...ORGS[0], id: "c-1", live: true } as Org)).toBe(WORKSPACE);
    expect(consoleAs(ORGS[0])).toBe("ops@sunrise");
  });
});

describe("the live web address", () => {
  it("sends every demo page to the workspace, and keeps the pages that sign-in needs", () => {
    for (const path of ["/", "/app", "/console", "/demo", "/login", "/signup", "/workspaces", "/reports", "/brief/abc"]) expect(liveDestination(path), path).toBe("/workspace");
    for (const path of ["/workspace", "/join", "/report", "/auth/callback", "/icon-192.png", "/offline.html", "/sw.js", "/_next/x"]) expect(liveDestination(path), path).toBeNull();
  });
});

describe("a lab value", () => {
  it("asks for attention only when it is outside a known range", () => {
    expect(["high", "low", "in_range", "no_range", "", null, undefined].map(attention)).toEqual([true, true, false, false, false, false, false]);
  });
});

describe("the chat on a client's website", () => {
  const key = "wk_abcdefghijklmnopqrstuvwx";
  it("may stand only on the saved websites", () => {
    expect(frameAncestors(["https://www.a.test", "https://b.test:8443"])).toBe("frame-ancestors https://www.a.test https://b.test:8443");
    for (const bad of [undefined, [], "https://a.test", ["*"], ["https://a.test; script-src *"], ["http://a.test"], ["https://*.a.test"], [7]]) {
      expect(frameAncestors(bad)).toBe("frame-ancestors 'none'");
    }
  });
  it("is the only page with a key, and works on a live deployment", () => {
    expect(widgetKey(`/widget/${key}`)).toBe(key);
    expect(widgetKey("/workspace")).toBeNull();
    expect(widgetKey(`/widget/${key}/../../workspace`)).toBeNull();
    expect(liveDestination(`/widget/${key}`)).toBeNull();
    expect(liveDestination("/widget.js")).toBeNull();
  });
  it("gives one line of code and reads one website on each line", () => {
    expect(widgetCode("https://app.test", key)).toBe(`<script src="https://app.test/widget.js" data-key="${key}" async></script>`);
    expect(originList(" https://a.test\n\nhttps://b.test, ")).toEqual(["https://a.test", "https://b.test"]);
  });
});

describe("a webhook", () => {
  const hook = { hook_id: "WH-1", url: "https://a.test", created_at: 0 };
  it("says what happened to the last message", () => {
    expect(webhookText({ ...hook, last: null })).toBe("No message yet.");
    const last = { status: "waiting" as const, detail: "The address did not answer.", tries: 2, kind: "refill.requested", at: 0 };
    expect(webhookText({ ...hook, last })).toMatch(/^Trying again: refill.requested.*did not answer\.$/);
    expect(webhookText({ ...hook, last: { ...last, status: "failed" } })).toMatch(/^Last message was given up/);
  });
});
