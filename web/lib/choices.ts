import type { Choice } from "./api";

const MOST_QUESTIONS = 3;

/** What the person chose, in words. The message to the server names the slot by its id. */
export function sayChoice({ action, title, when, send }: Choice): string {
  if (action === "Book") return `Book ${title}, ${when}`;
  const link = action === "Move" && / to S-/.test(send) ? "to" : "with";
  return `${action} my visit ${link} ${title}, ${when}`;
}

/** The choices of each doctor together, in the order of the answer. */
export function doctorsOf(choices: Choice[]): { name: string; slots: Choice[] }[] {
  return [...new Set(choices.map((c) => c.title))].map((name) => ({ name, slots: choices.filter((c) => c.title === name) }));
}

/** Questions of the organisation that this conversation did not ask yet. */
export function nextQuestions(prompts: string[], asked: string[]): string[] {
  const plain = (text: string) => text.trim().toLowerCase();
  const done = new Set(asked.map(plain));
  return prompts.filter((p) => !done.has(plain(p))).slice(0, MOST_QUESTIONS);
}
