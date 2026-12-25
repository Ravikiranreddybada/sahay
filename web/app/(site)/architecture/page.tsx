import type { Metadata } from "next";
import { Engine } from "@/components/site/Engine";
import { Action, Closing, PageHead, Rows, Section } from "@/components/site/parts";

export const metadata: Metadata = { title: "Architecture · Sahay", description: "How one question travels through the Sahay platform." };

const DOCS = "https://github.com/Ravikiranreddybada/sahay/blob/main/docs/11-platform";

export default function Page() {
  return (
    <>
      <PageHead title="How one question travels" actions={<><Action href={`${DOCS}/README.md`}>Read the documents</Action><Action href="/developers" quiet>Use the API</Action></>}>
        One LangGraph engine, one tool hub and one database serve every organisation.
      </PageHead>
      <Section id="layers" title="The layers" tint="mint">
        <Rows items={[
          { title: "Website", text: "Next.js on Vercel. It sends the message and shows each step as it happens." },
          { title: "API and session", text: "FastAPI on Render. The signed session says who is asking and for which organisation." },
          { title: "Organisation settings", text: "Agents, greeting and colour. They are read again for every message." },
          { title: "LangGraph engine", text: "Fixed steps with saved state. A confirmation can wait and continue later." },
          { title: "MCP tool hub", text: "Five tool servers. The hub adds the patient and checks which agents are on." },
          { title: "Search", text: "Keyword and vector search joined by rank, with one index for each organisation." },
          { title: "Data", text: "PostgreSQL on Neon for records, state and traces. Redis on Upstash for limits, locks and cache." },
          { title: "Model", text: "Hosted Gemini writes the words. An offline engine answers when it fails." },
        ]} />
      </Section>
      <Section id="graph" title="The graph" lead="Choose a message to see the steps it uses."><Engine /></Section>
      <Section id="apart" title="How organisations stay apart" tint="butter">
        <Rows items={[
          { title: "The session decides", text: "No address or message can choose another organisation. It is inside the signed token." },
          { title: "Separate copies", text: "Patients, bookings, settings, search indexes and saved answers all belong to one organisation." },
          { title: "Tested", text: "Automatic tests try to read across organisations and must fail to do so." },
          { title: "In the database", text: "For real clients, PostgreSQL row-level security locks every client table. This demo does not use it: here the separation is in the application." },
        ]} />
      </Section>
      <Section id="scale" title="Ready to grow, not grown yet">
        <Rows items={[
          { title: "Today", text: "One small server that sleeps when nobody uses it. The first answer can take a minute." },
          { title: "What helps", text: "The server keeps no conversation in memory, so more servers can share the work." },
          { title: "What changes first", text: "Organisations move from code to tables, and search moves to pgvector.", side: <a href={`${DOCS}/scalability.md`}>Scaling plan</a> },
        ]} />
      </Section>
      <Closing />
    </>
  );
}
