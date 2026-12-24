import { demoLink } from "./orgs";

export type Stop = { title: string; look: string; href: string };
export const consoleLink = (org: string, view: string) => `/console?org=${org}&view=${view}`;

const ASK: Record<string, [Omit<Stop, "href"> & { ask: string }, Omit<Stop, "href"> & { ask: string }]> = {
  sunrise: [
    { title: "Ask", ask: "What are the visiting hours?", look: "The answer names its source." },
    { title: "Book", ask: "Find a cardiologist", look: "Choose a time. The assistant asks before it books." },
  ],
  greenleaf: [
    { title: "Ask", ask: "What medicines am I taking?", look: "The list comes from the patient's record." },
    { title: "Check", ask: "When is Aarav's next vaccine due?", look: "The date comes from the child's schedule." },
  ],
  bluebell: [
    { title: "Ask", ask: "Do I need to fast before a lipid profile?", look: "The answer comes from the lab's own document." },
    { title: "Check", ask: "Show my HbA1c over time", look: "Each result has its date, its lab and its range." },
  ],
  harborline: [
    { title: "Ask", ask: "Which documents does a reimbursement claim need?", look: "The list comes from the insurer's document." },
    { title: "Check", ask: "What is the status of my claim CLM-55020?", look: "The amounts come from the claim record." },
  ],
};
const REPORT_LOOK: Record<string, string> = {
  sunrise: "Your booking is on the report. Change the order of the sections.",
  greenleaf: "The vaccines are on the report. Change the language to Hindi.",
  bluebell: "Change the reader to a doctor. The report shows more detail.",
  harborline: "Choose the patient Rahul. The missing documents appear.",
};

/** Five stops for one organisation: ask, book or check, report, connections, analytics. */
export function walkFor(org: string): Stop[] {
  const at = (href: string, n: number) => `${href}&walk=${n}`;
  const [ask, act] = ASK[org] ?? ASK.sunrise;
  const id = org in ASK ? org : "sunrise";
  return [
    { title: ask.title, look: ask.look, href: at(demoLink(id, ask.ask), 1) },
    { title: act.title, look: act.look, href: at(demoLink(id, act.ask), 2) },
    { title: "Report", look: REPORT_LOOK[id], href: at(consoleLink(id, "reports"), 3) },
    { title: "Connections", look: "See what a client can connect. The demo asks for no key.", href: at(consoleLink(id, "connections"), 4) },
    { title: "Analytics", look: "These numbers come from your own chat.", href: at(consoleLink(id, "analytics"), 5) },
  ];
}

/** The stop in the address, or null when the visitor is not on a walk. */
export function stopIn(value: string | undefined, stops: Stop[]): number | null {
  const n = Number(value);
  return Number.isInteger(n) && n >= 1 && n <= stops.length ? n : null;
}
