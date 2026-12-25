import type { Metadata } from "next";
import { Engine } from "@/components/site/Engine";
import { OrgTabs } from "@/components/site/OrgTabs";
import { Action, Closing, PageHead, Rows, Section } from "@/components/site/parts";
import { FEATURES } from "@/lib/site";
import s from "@/components/site/site.module.css";

export const metadata: Metadata = { title: "Platform · Sahay", description: "What the Sahay platform does today and what is planned." };

export default function Page() {
  return (
    <>
      <PageHead title="One engine, set up for each organisation" actions={<><Action href="/console">Open the console</Action><Action href="/architecture" quiet>See the architecture</Action></>}>
        You choose the agents, the documents and the look. The safety rules stay the same for everyone.
      </PageHead>
      <Section id="parts" title="What you set up" tint="mint">
        <Rows items={[
          { title: "Agents", text: "Switch booking, medicines, reports, billing and other agents on or off. The change works from the next message." },
          { title: "Knowledge", text: "Each organisation searches its own documents and a shared set of MedlinePlus topics. The console shows which passage a question finds." },
          { title: "Brand", text: "Choose a colour and a greeting. Every colour offered is readable on white." },
          { title: "Requests", text: "Refill requests and care requests wait in one list for your staff." },
          { title: "Numbers", text: "See questions, sources, hand-offs, speed and model cost." },
        ]} />
      </Section>
      <Section id="engine" title="One path for each message" lead="A fixed graph decides the order. The model cannot skip a step."><Engine /></Section>
      <Section id="orgs" title="Four set-ups to compare" tint="butter"><OrgTabs /></Section>
      <Section id="status" title="What works, and what is planned" lead="“Works” means that it is in the code and has a test.">
        <div className={s.tableWrap} tabIndex={0} role="region" aria-labelledby="status">
          <table className={s.table}>
            <thead><tr><th scope="col">Service</th><th scope="col">Works now</th><th scope="col">Planned</th></tr></thead>
            <tbody>{FEATURES.map((f) => <tr key={f.name}><th scope="row">{f.name}</th><td>{f.works}</td><td>{f.planned}</td></tr>)}</tbody>
          </table>
        </div>
      </Section>
      <Closing />
    </>
  );
}
