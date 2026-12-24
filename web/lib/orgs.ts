// The fictional demo organisations, as the pages show them before the API answers.
// Mirrors backend/sahay/tenancy/catalog.py; tests/site.test.ts fails when they differ.
export type AgentState = { id: string; name: string; summary: string; locked: boolean; enabled: boolean };
export type Org = {
  id: string; name: string; kind: string; city: string; tagline: string; accent: string; accent_hex: string;
  greeting: string; prompts: string[]; agents: AgentState[]; customised: boolean;
  live?: boolean; role?: string; // only the API sends these: a live client, and what the signed-in person may do there
};

export const ACCENTS: Record<string, string> = {
  teal: "#0f5c55", blue: "#1f4e8c", clay: "#8f3f1f", plum: "#6b2f55",
  slate: "#34424f", olive: "#4d5a16", brick: "#8a2b2b", forest: "#245c3f",
};

export const AGENTS: { id: string; name: string; summary: string; locked?: boolean }[] = [
  { id: "safety", name: "Safety agent", summary: "Finds emergencies with fixed rules and sends people to 112.", locked: true },
  { id: "knowledge", name: "Knowledge agent", summary: "Answers from approved documents and shows the source.", locked: true },
  { id: "handoff", name: "Hand-off agent", summary: "Records a care request with the conversation attached.", locked: true },
  { id: "doctors", name: "Doctor finder", summary: "Finds doctors and open times by specialty." },
  { id: "appointments", name: "Appointment agent", summary: "Books, lists, moves and cancels appointments after a confirmation." },
  { id: "reports", name: "Report agent", summary: "Tracks lab bookings, finds tests and shows results over time." },
  { id: "medicines", name: "Medicine agent", summary: "Lists medicines, checks recorded interactions and records refill requests." },
  { id: "billing", name: "Billing and insurance agent", summary: "Shows claims, pending documents and network hospitals." },
  { id: "journeys", name: "Care journey agent", summary: "Follows vaccination schedules and planned surgery." },
  { id: "pharmacy", name: "Pharmacy order agent", summary: "Tracks and cancels medicine orders." },
];

const org = (o: Omit<Org, "agents" | "accent_hex" | "customised">, on: string[]): Org => ({
  ...o, accent_hex: ACCENTS[o.accent], customised: false,
  agents: AGENTS.map((a) => ({ id: a.id, name: a.name, summary: a.summary, locked: !!a.locked, enabled: !!a.locked || on.includes(a.id) })),
});

export const ORGS: Org[] = [
  org({ id: "sunrise", name: "Sunrise Hospital", kind: "hospital", city: "Bangalore", accent: "teal",
    tagline: "Multispecialty hospital with 24-hour emergency care",
    greeting: "Hello. I can help with doctors, appointments, reports, medicines and billing.",
    prompts: ["Find a cardiologist", "What are the visiting hours?", "Show my appointments", "Refill Glycomet 500", "What is high blood pressure?"],
  }, ["doctors", "appointments", "reports", "medicines", "billing", "journeys"]),
  org({ id: "greenleaf", name: "Greenleaf Family Clinic", kind: "clinic", city: "Hyderabad", accent: "olive",
    tagline: "Family clinic for adults and children",
    greeting: "Hello. I can help you see a doctor, plan vaccines and check your medicines.",
    prompts: ["Find a pediatrician", "When is Aarav's next vaccine due?", "What medicines am I taking?", "Do you take walk-in patients?"],
  }, ["doctors", "appointments", "medicines", "journeys"]),
  org({ id: "bluebell", name: "Bluebell Diagnostics", kind: "diagnostics", city: "Mumbai", accent: "blue",
    tagline: "Lab tests with home sample collection",
    greeting: "Hello. I can help you find a test, prepare for it and track your report.",
    prompts: ["When will my report LAB-7781 be ready?", "What does a lipid profile cost?", "Do I need to fast before a lipid profile?", "Show my HbA1c over time"],
  }, ["reports"]),
  org({ id: "harborline", name: "Harborline Health Cover", kind: "insurance", city: "Delhi", accent: "clay",
    tagline: "Health insurance for families",
    greeting: "Hello. I can help with claims, documents and cashless hospitals.",
    prompts: ["What is the status of my claim CLM-55020?", "Show my claims", "Which documents does a reimbursement claim need?", "Find cashless hospitals in Bangalore"],
  }, ["billing"]),
];

export const KIND_LABEL: Record<string, string> = {
  hospital: "Hospital", clinic: "Clinic", diagnostics: "Diagnostic centre", insurance: "Insurer",
};

export const orgById = (id: string | null | undefined): Org => ORGS.find((o) => o.id === id) ?? ORGS[0];
export const demoLink = (orgId: string, question?: string) =>
  `/demo?org=${orgId}${question ? `&q=${encodeURIComponent(question)}` : ""}`;
