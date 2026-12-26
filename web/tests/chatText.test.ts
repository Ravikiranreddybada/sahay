import { describe, expect, it } from "vitest";
import { aroundList, blocksOf, firstPart, headline, plainAnswer, sourceLinks, spansOf, type Block } from "@/lib/answer";
import { doctorsOf, nextQuestions, sayChoice } from "@/lib/choices";
import type { Choice } from "@/lib/api";

const MEDICINES = "Your current medicines: Glycomet 500 (metformin) - 1 tablet after dinner, from Dr. Sanjay Gupta; Shelcal 500 (calcium carbonate + cholecalciferol) - 1 tablet after lunch, from Dr. Sanjay Gupta. Interaction coverage is unknown for some of these medicines. Please ask your pharmacist or doctor.";
const words = (blocks: Block[]) => blocks.map((b) => (b.kind === "text" ? b.text : b.items.map((i) => [i.lead, i.text].filter(Boolean).join(" ")).join(" "))).join(" ");

describe("the shape of an answer", () => {
  it("shows medicines as a list, and keeps the safety sentence outside it", () => {
    expect(blocksOf([MEDICINES])).toEqual([
      { kind: "text", text: "Your current medicines:" },
      { kind: "list", start: null, items: [
        { lead: "Glycomet 500 (metformin)", text: "1 tablet after dinner, from Dr. Sanjay Gupta" },
        { lead: "Shelcal 500 (calcium carbonate + cholecalciferol)", text: "1 tablet after lunch, from Dr. Sanjay Gupta" },
      ] },
      { kind: "text", text: "Interaction coverage is unknown for some of these medicines. Please ask your pharmacist or doctor." },
    ]);
  });

  it("loses no word", () => {
    const only = (text: string) => text.match(/[\p{L}\p{N}₹%]+/gu);
    expect(only(words(blocksOf([MEDICINES])))).toEqual(only(MEDICINES));
  });

  it("keeps a sentence as it is when it is not clearly a list", () => {
    for (const text of ["Take it with food; do not crush it.", "Note: call first. Then come; bring the card.", "Tests: lipid (fasting; 12 hours); thyroid.", "Your HbA1c: 5.9 % on 9 Jun."]) {
      expect(blocksOf([text])).toEqual([{ kind: "text", text }]);
    }
  });

  it("never cuts a range of a dose", () => {
    for (const text of ["Take 1 - 2 tablets after food", "Dolo 650 - 1 tablet"]) {
      expect(blocksOf([`- ${text}`])).toEqual([{ kind: "list", start: null, items: [{ text }] }]);
    }
  });

  it("stays a sentence when the end of the last item is not certain", () => {
    for (const end of ["from Dr. K. Rao. Coverage is unknown.", "Vitamin D. Coverage is unknown.", "Shelcal. 2 of these were not checked.", "Shelcal। डॉक्टर से पूछें।"]) {
      const text = `Your medicines: Glycomet; ${end}`;
      expect(blocksOf([text])).toEqual([{ kind: "text", text }]);
    }
  });

  it("takes a headline from a greeting only at the end of a sentence", () => {
    expect(headline("Hello. I can help.")).toEqual({ first: "Hello.", rest: "I can help." });
    for (const text of ["Welcome to St. John's Hospital. I can help.", "Welcome to K. Rao Clinic. I can help."]) {
      expect(headline(text).first).not.toMatch(/(St|K)\.$/);
    }
  });

  it("reads dashes and numbers as lists", () => {
    expect(blocksOf(["Bring:", "- Your card", "- Old reports", "3. Pay", "4. Leave"])).toEqual([
      { kind: "text", text: "Bring:" },
      { kind: "list", start: null, items: [{ text: "Your card" }, { text: "Old reports" }] },
      { kind: "list", start: 3, items: [{ text: "Pay" }, { text: "Leave" }] },
    ]);
  });

  it("writes dates for people, and leaves ids alone", () =>
    expect(blocksOf(["Due on 2026-12-29 (REP-2026-12-29)."])).toEqual([{ kind: "text", text: "Due on 29 Dec 2026 (REP-2026-12-29)." }]));

  it("finds bold words", () => expect(spansOf("Take **one** tablet")).toEqual([{ text: "Take " }, { text: "one", strong: true }, { text: " tablet" }]));

  it("grows without a change of shape, and ends complete", () => {
    const all = blocksOf([MEDICINES]);
    expect(firstPart(all, 1)).toEqual(all);
    const half = firstPart(all, 0.5);
    expect(half.map((b) => b.kind)).toEqual(["text", "list"]);
    expect(words(all).startsWith(words(half))).toBe(true);
  });

  it("copies the text without the marks", () =>
    expect(plainAnswer("Due 2026-12-29. [tool:get_vaccination_schedule]\n\nBye")).toBe("Due 29 Dec 2026.\nBye"));

  it("opens a document, and only names a record", () =>
    expect(sourceLinks("A [sunrise_visiting#visiting-hours] B [sunrise_visiting#visiting-hours] C [tool:list_claims]")).toEqual([
      { name: "Visiting hours", passage: "sunrise_visiting#visiting-hours" }, { name: "Claim records", passage: null }]));

  it("names the records of the turn when the text has no marks", () => {
    expect(sourceLinks("Your medicines: A.", ["tool:get_medication_list"])).toEqual([{ name: "Medicine records", passage: null }]);
    expect(sourceLinks("A [tool:list_claims]", ["tool:get_medication_list"])).toEqual([{ name: "Claim records", passage: null }]);
  });

  it("puts the cards where the list was", () =>
    expect(aroundList(["Open times:", "- Dr. Rao, Sat 26 Dec, 10:00, in clinic, ₹900 (S-201)", "- Bring your card", "Which one?"]))
      .toEqual({ before: ["Open times:"], after: ["- Bring your card", "Which one?"] }));
});

describe("choices", () => {
  const slot = (title: string, when: string, action = "Book"): Choice => ({ title, when, action, mode: "video", fee: 900, send: `${action} slot S-1` }) as Choice;

  it("say what the person chose, not the id of the slot", () => {
    expect(sayChoice(slot("Dr. Rao", "Sun 27 Dec, 10:00"))).toBe("Book Dr. Rao, Sun 27 Dec, 10:00");
    expect(sayChoice(slot("Dr. Rao", "Sun 27 Dec, 10:00", "Cancel"))).toBe("Cancel my visit with Dr. Rao, Sun 27 Dec, 10:00");
    expect(sayChoice(slot("Dr. Rao", "Sun 27 Dec, 10:00", "Move"))).toBe("Move my visit with Dr. Rao, Sun 27 Dec, 10:00");
    expect(sayChoice({ ...slot("Dr. Rao", "Sun 27 Dec, 10:00", "Move"), send: "Move appointment BKG-1 to S-2" })).toBe("Move my visit to Dr. Rao, Sun 27 Dec, 10:00");
  });

  it("group the times of each doctor", () =>
    expect(doctorsOf([slot("Dr. Rao", "A"), slot("Dr. Das", "B"), slot("Dr. Rao", "C")]).map((d) => [d.name, d.slots.length])).toEqual([["Dr. Rao", 2], ["Dr. Das", 1]]));

  it("suggest only questions that were not asked", () =>
    expect(nextQuestions(["One?", "Two?", "Three?", "Four?", "Five?"], ["two? ", "Other"])).toEqual(["One?", "Three?", "Four?"]));
});
