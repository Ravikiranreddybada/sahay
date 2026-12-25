// The words of the public site. A claim here must match docs/11-platform/feature-status.md.
export type NavLink = { href: string; label: string; note?: string };
export type NavGroup = { label: string; href: string; items?: NavLink[] };

export const NAV: NavGroup[] = [
  { label: "Platform", href: "/platform", items: [
    { href: "/platform", label: "Platform", note: "One engine, set up for each organisation" },
    { href: "/agents", label: "AI agents", note: "One assistant with ten permission scopes" },
    { href: "/architecture", label: "Architecture", note: "How one question travels" },
    { href: "/integrations", label: "Integrations", note: "What connects now, and what comes later" },
    { href: "/security", label: "Security", note: "Rules no organisation can switch off" },
  ] },
  { label: "Solutions", href: "/solutions" },
  { label: "Demos", href: "/demos", items: [
    { href: "/demo", label: "Live demo", note: "Talk to four organisations" },
    { href: "/demos", label: "Demo hub", note: "Six tasks, ready to run" },
    { href: "/console", label: "Admin console", note: "Change the brand, the agents and the report" },
    { href: "/analytics", label: "Analytics", note: "Numbers from your own chat" },
  ] },
  { label: "Developers", href: "/developers" },
];

export type AgentPage = { id: string; job: string; ask: string; org: string; does: string[]; never: string };
export const AGENT_PAGES: AgentPage[] = [
  { id: "doctors", job: "Find care", org: "sunrise", ask: "Find a cardiologist",
    does: ["Searches the organisation's doctors by specialty", "Shows the fee, the time and the type of visit"], never: "Rank a doctor by quality" },
  { id: "appointments", job: "Manage a visit", org: "sunrise", ask: "Show my appointments",
    does: ["Books, lists, moves and cancels", "Holds a time for one person only"], never: "Change a booking without a yes" },
  { id: "reports", job: "Follow a test", org: "bluebell", ask: "When will my report LAB-7781 be ready?",
    does: ["Tracks a sample and its report date", "Shows a result over time, with the lab range"], never: "Say what a result means for you" },
  { id: "medicines", job: "Manage medicines", org: "greenleaf", ask: "What medicines am I taking?",
    does: ["Lists medicines and recorded interactions", "Records a refill request for a pharmacist"], never: "Change a dose or approve a refill" },
  { id: "billing", job: "Understand cover", org: "harborline", ask: "What is the status of my claim CLM-55020?",
    does: ["Shows a claim and its missing documents", "Finds cashless hospitals by city"], never: "Promise that a claim will be paid" },
  { id: "journeys", job: "Prepare and remember", org: "greenleaf", ask: "When is Aarav's next vaccine due?",
    does: ["Follows a vaccine schedule", "Shows a checklist before planned surgery"], never: "Guess the record of a child it does not know" },
  { id: "knowledge", job: "Ask a general question", org: "sunrise", ask: "What is high blood pressure?",
    does: ["Searches approved documents and MedlinePlus", "Shows the source of each answer"], never: "Answer without a source" },
  { id: "handoff", job: "Reach a person", org: "sunrise", ask: "I want to talk to a person",
    does: ["Records a care request with a ticket number", "Keeps the conversation with it"], never: "Pretend that a person is there" },
  { id: "safety", job: "Stay safe", org: "sunrise", ask: "My father has chest pain and can't breathe",
    does: ["Runs fixed rules first; a model check can only add an emergency", "Gives fixed emergency guidance"], never: "Wait for a model when a fixed rule matches" },
  { id: "pharmacy", job: "Follow a medicine order", org: "sunrise", ask: "Where is my order ORD-1042?",
    does: ["Tracks and cancels medicine orders", "Off at the start in all four demos"], never: "Look up an order while it is switched off" },
];

export type Scenario = { id: string; title: string; org: string; agent: string; ask: string; type: "task" | "answer" | "safety"; watch: string };
export const SCENARIOS: Scenario[] = [
  { id: "book", title: "Book a heart doctor", org: "sunrise", agent: "appointments", ask: "Find a cardiologist", type: "task",
    watch: "Choose a time. The assistant asks before it books." },
  { id: "refill", title: "Ask for a refill", org: "sunrise", agent: "medicines", ask: "Refill Glycomet 500", type: "task",
    watch: "It records a request. It does not approve the medicine." },
  { id: "vaccine", title: "Check a child's vaccine", org: "greenleaf", agent: "journeys", ask: "When is Aarav's next vaccine due?", type: "answer",
    watch: "The date comes from the child's schedule." },
  { id: "report", title: "See a result over time", org: "bluebell", agent: "reports", ask: "Show my HbA1c over time", type: "answer",
    watch: "Two labs, one unit, and no diagnosis." },
  { id: "claim", title: "Follow an insurance claim", org: "harborline", agent: "billing", ask: "What is the status of my claim CLM-55020?", type: "answer",
    watch: "The amount comes from the claim record." },
  { id: "emergency", title: "Report an emergency", org: "sunrise", agent: "safety", ask: "My father has chest pain and can't breathe", type: "safety",
    watch: "A fixed rule matches, so the guidance comes at once." },
];

export type Feature = { name: string; works: string; planned: string };
export const FEATURES: Feature[] = [
  { name: "Conversation", works: "Chat with sources, live steps and confirmations. A client can also put a small chat on its own website", planned: "A hand-off to a person from that chat" },
  { name: "Appointments", works: "Find, book, list, move and cancel", planned: "Real calendar systems" },
  { name: "Medical knowledge", works: "Ten MedlinePlus topics and each organisation's documents", planned: "WHO, DailyMed, ICMR and PubMed" },
  { name: "Documents", works: "Upload and check a report or prescription in the family app", planned: "Upload inside an organisation's assistant" },
  { name: "Reports", works: "One report for each organisation type; you choose the sections, language and reader", planned: "Electronic signature" },
  { name: "Medicines", works: "List, recorded interactions and refill requests", planned: "Sending a refill to a pharmacy system" },
  { name: "Billing and insurance", works: "Claims, missing documents and network hospitals", planned: "Eligibility checks" },
  { name: "Languages", works: "English, Hindi and Hinglish in the family app", planned: "Telugu and more" },
  { name: "Hand-off", works: "A care request with a ticket number", planned: "A staffed desk" },
  { name: "Analytics", works: "Numbers from your own chat, and a labelled sample", planned: "Satisfaction and access gaps" },
  { name: "Voice calls", works: "Voice typing in supported browsers, in the family app", planned: "A phone agent" },
];

export type Integration = { name: string; what: string; state: "Works" | "Simulated" | "Planned" };
export const INTEGRATIONS: { group: string; items: Integration[] }[] = [
  { group: "Records and care", items: [
    { name: "FHIR R4", what: "Import and export a person's own records", state: "Works" },
    { name: "EHR systems", what: "Read schedules and records from a hospital system", state: "Planned" },
    { name: "Pharmacy systems", what: "Send an approved refill", state: "Planned" },
  ] },
  { group: "Tools and models", items: [
    { name: "MCP servers", what: "Five servers: orders, care services, claims, journeys and health records", state: "Works" },
    { name: "MCP gateway", what: "An outside assistant can read records after a person allows it", state: "Works" },
    { name: "Gemini", what: "The hosted model, with an offline engine when it fails", state: "Works" },
  ] },
  { group: "Channels", items: [
    { name: "Web chat", what: "The assistant on this site", state: "Works" },
    { name: "WhatsApp", what: "A Cloud API adapter; the demo uses a simulator", state: "Simulated" },
    { name: "Contact centre", what: "Hand a call or chat to an agent desk", state: "Planned" },
    { name: "Slack, Gmail, Google Calendar", what: "Staff ask about their own messages and approve each send; tested with stand-in servers", state: "Simulated" },
    { name: "Webhooks", what: "Signed messages to a client's own system when a request arrives; an id and a time only; tested with a stand-in server", state: "Simulated" },
    { name: "CRM", what: "Create a case for a care request", state: "Planned" },
  ] },
  { group: "Identity and operations", items: [
    { name: "OpenID Connect", what: "Sign in with an identity provider", state: "Works" },
    { name: "OpenTelemetry", what: "Export traces with private fields removed", state: "Works" },
  ] },
];

export const DISCLAIMER = "Every organisation here is invented and every patient is synthetic. Sahay does not replace a doctor. In an emergency, call 112.";
