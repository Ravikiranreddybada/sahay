import type { Metadata } from "next";
import Link from "next/link";
import { Action, Closing, PageHead, Rows, Section } from "@/components/site/parts";
import { AGENTS, demoLink } from "@/lib/orgs";
import { AGENT_PAGES } from "@/lib/site";

export const metadata: Metadata = { title: "AI agents · Sahay", description: "One assistant with ten permission scopes: what each one does and what it never does." };

const locked = new Set(AGENTS.filter((a) => a.locked).map((a) => a.id));
const rows = (always: boolean) => AGENT_PAGES.filter((a) => locked.has(a.id) === always).map((a) => ({
  title: AGENTS.find((x) => x.id === a.id)!.name,
  text: <><ul>{a.does.map((d) => <li key={d}>{d}</li>)}</ul><p><strong>Never:</strong> {a.never.charAt(0).toLowerCase() + a.never.slice(1)}.</p></>,
  side: <Link href={demoLink(a.org, a.ask)}>Ask “{a.ask}”</Link>,
}));

export default function Page() {
  return (
    <>
      <PageHead title="One assistant. Ten permission scopes." actions={<Action href="/console">Switch agents on or off</Action>}>
        We call each scope an agent. It owns a few tools, and one graph uses them. Switch a scope off and its tools are refused, even if the model asks for them.
      </PageHead>
      <Section id="choose" title="Agents you choose" tint="mint"><Rows items={rows(false)} /></Section>
      <Section id="always" title="Agents that are always on" lead="No organisation can switch these off."><Rows items={rows(true)} /></Section>
      <Closing />
    </>
  );
}
