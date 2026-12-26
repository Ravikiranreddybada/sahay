import { expect, test } from "vitest";
import { firstWords } from "@/lib/reveal";

const ANSWER = "Visiting hours are 17:00 to 19:00 [hours#visit].\n\nTwo visitors  at a time.";

test("shows whole words and keeps the line breaks", () => {
  expect(firstWords(ANSWER, 2)).toBe("Visiting hours ");
  expect(firstWords(ANSWER, 8)).toBe("Visiting hours are 17:00 to 19:00 [hours#visit].\n\nTwo ");
});

test("the last step is the answer exactly as the server sent it", () => {
  expect(firstWords(ANSWER, 999)).toBe(ANSWER);
});
