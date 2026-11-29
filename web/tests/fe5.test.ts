import { describe, expect, it } from "vitest";
import { messages } from "@/lib/i18n";

function keys(value: unknown, prefix = ""): string[] {
  if (!value || typeof value !== "object" || Array.isArray(value)) return [prefix];
  return Object.entries(value).flatMap(([key, child]) => keys(child, prefix ? `${prefix}.${key}` : key));
}

describe("shared translations", () => {
  it("test_fe5_every_locale_has_the_same_message_keys", () => {
    const expected = keys(messages.en).sort();
    expect(keys(messages.hi).sort()).toEqual(expected);
    expect(keys(messages.hinglish).sort()).toEqual(expected);
  });

  it("test_fe5_each_locale_has_nonempty_copy", () => {
    for (const locale of Object.values(messages)) {
      for (const key of keys(locale)) {
        const value = key.split(".").reduce<unknown>((part, segment) => (part as Record<string, unknown>)[segment], locale);
        expect(typeof value).toBe("string");
        expect((value as string).trim().length).toBeGreaterThan(0);
      }
    }
  });
});
