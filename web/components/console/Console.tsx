"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Activity, Arrow as Plug, Book, ChatIcon as Inbox, Check, Gauge, Panel as BrandIcon, Person, Sheet } from "@/components/Icons";
import { delJSON, inOrg, postJSON } from "@/lib/api";
import { demoLink, KIND_LABEL, ORGS, orgById, type Org } from "@/lib/orgs";
import { readParam, writeParam } from "@/lib/urlState";
import { useView } from "@/lib/useView";
import { Walk } from "@/components/site/Walk";
import { ConnectionsPanel } from "./ConnectionsPanel";
import { ConsoleShell, type NavGroup, useOrgChange } from "./ConsoleShell";
import { Dashboard } from "./Dashboard";
import { Agents, Brand, KnowledgePanel, Requests, type Save } from "./Panels";
import { ReportsPanel } from "./ReportsPanel";
import { WorkReports } from "./WorkReports";
import s from "./console.module.css";

type View = "setup" | "brand" | "agents" | "knowledge" | "connections" | "reports" | "requests" | "analytics" | "orgreport";
const GROUPS: NavGroup<View>[] = [
  { title: "Set up", items: [{ id: "setup", label: "Overview", icon: Check }, { id: "brand", label: "Brand", icon: BrandIcon }, { id: "agents", label: "Agents", icon: Person }, { id: "knowledge", label: "Knowledge", icon: Book }, { id: "connections", label: "Connections", icon: Plug }] },
  { title: "Run", items: [{ id: "reports", label: "Reports", icon: Sheet }, { id: "requests", label: "Requests", icon: Inbox }, { id: "analytics", label: "Analytics", icon: Gauge }, { id: "orgreport", label: "Work reports", icon: Sheet }] },
];
const TITLES: Record<View, [string, string]> = {
  setup: ["Set up your assistant", "The assistant already works. Change what you want."],
  brand: ["Brand", "The colour and the first words that people see."],
  agents: ["Agents", "A change works from the next message."],
  knowledge: ["Knowledge", "The documents this assistant can use, and what a question finds."],
  connections: ["Connections", "The AI model and the health data behind the answers."],
  reports: ["Reports", "Choose what the report shows. The preview follows each choice."],
  requests: ["Requests", "Refills and care requests from your own demo chats."],
  analytics: ["Analytics", "Numbers from your own demo chats, or sample data."],
  orgreport: ["Work reports", "What an organisation gets each week or month. This one is a sample."],
};

const VIEWS = Object.keys(TITLES) as View[];
type Start = { view?: string; walk?: string };

export function Console({ start, view, walk }: Start & { start?: string }) {
  const [orgId, setOrgId] = useState(orgById(start).id);
  const [open, setOpen] = useView(VIEWS, view, "setup"); // here, so a change of workspace keeps the view
  useEffect(() => {
    const onBack = () => setOrgId(orgById(readParam("org") ?? start).id);
    window.addEventListener("popstate", onBack);
    return () => window.removeEventListener("popstate", onBack);
  }, [start]);
  return <Workspace key={orgId} orgId={orgId} onSwitch={(id) => { setOrgId(id); writeParam("org", id); }} view={open} setView={setOpen} walk={walk} />;
}

type WorkspaceProps = { orgId: string; onSwitch: (id: string) => void; view: View; setView: (next: View) => void; walk?: string };

function Workspace({ orgId, onSwitch, view, setView, walk }: WorkspaceProps) {
  const as = inOrg("ops", orgId);
  const state = useOrgChange(as, orgById(orgId));
  const { org, busy, ready, change } = state;
  const save: Save = (changes) => change(() => postJSON<Org>("v1/org/settings", changes, as), "Saved. The assistant uses it now.");
  const open = (next: View) => { setView(next); state.clear(); };

  return (
    <ConsoleShell state={state} groups={GROUPS} view={view} open={open} title={TITLES[view]}
      waiting="Opening the workspace. The free server can need a minute to start."
      top={(
        <label className={s.switcher}>Workspace
          <select value={orgId} onChange={(e) => onSwitch(e.target.value)}>{ORGS.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
          <span>{KIND_LABEL[org.kind]}, {org.city}</span>
        </label>
      )}
      foot={<p className={s.private}><Activity size={16} /> Only you see these changes. They are removed after a while.</p>}
      banner={walk && <div className={s.walk}><Walk org={orgId} at={walk} /></div>}
      action={<Link className={s.open} href={demoLink(orgId)}>Open the assistant</Link>}>
      {view === "setup" && <Setup org={org} open={open} />}
      {view === "brand" && <Brand key={`${org.accent}${org.greeting}`} org={org} busy={busy} save={save} />}
      {view === "agents" && <Agents org={org} busy={busy} save={save} />}
      {view === "knowledge" && <KnowledgePanel org={org} />}
      {view === "connections" && <ConnectionsPanel org={org} />}
      {view === "reports" && <ReportsPanel org={org} />}
      {view === "requests" && <Requests org={org} />}
      {view === "analytics" && <Dashboard org={orgId} />}
      {view === "orgreport" && <WorkReports org={org} />}
      {org.customised && (view === "setup" || view === "brand" || view === "agents") && (
        <button type="button" className={s.quiet} disabled={busy} onClick={() => void change(() => delJSON<Org>("v1/org/settings", as), "Back to the start values.")}>Undo all my changes</button>
      )}
    </ConsoleShell>
  );
}

function Setup({ org, open }: { org: Org; open: (view: View) => void }) {
  const on = org.agents.filter((a) => a.enabled).length;
  const steps: { title: string; text: string; go: React.ReactNode }[] = [
    { title: "Brand", text: `The colour is ${org.accent}. “${org.greeting}”`, go: <button type="button" onClick={() => open("brand")}>Change the brand</button> },
    { title: "Agents", text: `${on} of ${org.agents.length} agents are on.`, go: <button type="button" onClick={() => open("agents")}>Choose agents</button> },
    { title: "Knowledge", text: "The demo documents are ready. Test which passage a question finds.", go: <button type="button" onClick={() => open("knowledge")}>Test a question</button> },
    { title: "Connections", text: "The demo runs on defaults and needs no key. See what a client can connect.", go: <button type="button" onClick={() => open("connections")}>See the connections</button> },
    { title: "Reports", text: "Choose the sections, the language and the reader.", go: <button type="button" onClick={() => open("reports")}>Change the report</button> },
    { title: "Launch", text: "Talk to the assistant as a patient. Then come back for the numbers.", go: <Link href={demoLink(org.id)}>Talk to it</Link> },
  ];
  return <ol className={s.setup}>{steps.map((x) => <li key={x.title}><div><h3>{x.title}</h3><p>{x.text}</p></div>{x.go}</li>)}</ol>;
}
