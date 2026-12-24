import type { Metadata } from "next";
import { Closing, PageHead, Rows, Section, State } from "@/components/site/parts";
import { INTEGRATIONS } from "@/lib/site";

export const metadata: Metadata = { title: "Integrations · Sahay", description: "Which systems Sahay connects to now and which are planned." };

export default function Page() {
  return (
    <>
      <PageHead title="Connections, with an honest label">
        <strong>Works</strong> is in the code and tested. <strong>Simulated</strong> runs against a stand-in. <strong>Planned</strong> is not built.
      </PageHead>
      {INTEGRATIONS.map((g, i) => (
        <Section key={g.group} id={`group-${i}`} title={g.group} tint={i % 2 === 0}>
          <Rows items={g.items.map((x) => ({ title: x.name, text: x.what, side: <State value={x.state} /> }))} />
        </Section>
      ))}
      <Section id="tools" title="Why tools use MCP" lead="The Model Context Protocol is an open way to give tools to a model.">
        <Rows items={[
          { title: "One gate", text: "Every tool call goes through one hub. It adds the patient from the session and refuses a tool that is switched off." },
          { title: "Easy to replace", text: "A demo server can become your real system. The graph does not change." },
          { title: "Outside use", text: "Another assistant can read a person's records only after that person allows it. It can never change them." },
        ]} />
      </Section>
      <Closing />
    </>
  );
}
