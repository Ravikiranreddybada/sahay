"use client";
import { useState } from "react";
import { Activity, Arrow as Plug, Book, ChatIcon as Inbox, ChatIcon as Apps, Check, Gauge, Heart, Panel as BrandIcon, Person, Sheet } from "@/components/Icons";
import { ConsoleShell, type NavGroup, useOrgChange } from "@/components/console/ConsoleShell";
import { Dashboard } from "@/components/console/Dashboard";
import { Agents, Brand, type Save } from "@/components/console/Panels";
import { ReportsPanel } from "@/components/console/ReportsPanel";
import { WorkReports } from "@/components/console/WorkReports";
import { useLoad } from "@/components/console/useLoad";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import { KIND_LABEL, type Org } from "@/lib/orgs";
import { canManage, type Connections, type View, viewsFor } from "@/lib/workspace";
import { AppsPage } from "./AppsPage";
import { ConnectionsPage } from "./ConnectionsPage";
import { DocumentsPage } from "./DocumentsPage";
import { PatientsPage } from "./PatientsPage";
import { PeoplePage } from "./PeoplePage";
import { RequestsPage } from "./RequestsPage";
import { Leave } from "./SignIn";
import { UsagePage } from "./UsagePage";
import { WebsitePage } from "./WebsitePage";
import c from "@/components/console/console.module.css";

const GROUPS: NavGroup<View>[] = [
  { title: "Set up", items: [{ id: "setup", label: "Overview", icon: Check }, { id: "connections", label: "Connections", icon: Plug }, { id: "documents", label: "Documents", icon: Book }, { id: "website", label: "Website chat", icon: Inbox }, { id: "brand", label: "Brand", icon: BrandIcon }, { id: "agents", label: "Agents", icon: Activity }, { id: "people", label: "People", icon: Person }] },
  { title: "Run", items: [{ id: "patients", label: "Patients", icon: Heart }, { id: "reports", label: "Reports", icon: Sheet }, { id: "requests", label: "Requests", icon: Inbox }, { id: "apps", label: "Apps", icon: Apps }, { id: "analytics", label: "Analytics", icon: Gauge }, { id: "orgreport", label: "Work reports", icon: Sheet }, { id: "usage", label: "Usage", icon: Gauge }] },
];
const TITLES: Record<View, [string, string]> = {
  setup: ["Overview", "What is ready, and what to do next."],
  connections: ["Connections", "Your own AI model, hospital records, medicine data and staff apps."],
  documents: ["Documents", "The assistant answers from these after you approve them."],
  brand: ["Brand", "The colour and the first words that your patients see."],
  agents: ["Agents", "A change works from the next message."],
  website: ["Website chat", "A small chat on your own website, for everybody."],
  people: ["People", "Who can open this workspace, and what each person can do."],
  patients: ["Patients", "Attach the right hospital record, then invite the patient."],
  reports: ["Reports", "Choose what the report shows, then make it for a patient."],
  requests: ["Requests", "What patients asked your team to do."],
  apps: ["Apps", "Ask about your own Slack, Gmail and calendar."],
  analytics: ["Analytics", "Numbers from the chats of your patients."],
  orgreport: ["Work reports", "Your organisation's week or month, in numbers."],
  usage: ["Usage", "What your assistant used, and your limits."],
};

export function WorkspaceConsole({ start, view: first }: { start: Org; view?: string }) {
  const state = useOrgChange(WORKSPACE, start);
  const { org, busy, change } = state;
  const allowed = viewsFor(org.role);
  const [view, setView] = useState<View>(allowed.find((v) => v === first) ?? "setup");
  const open = (next: View) => { setView(next); state.clear(); };
  const save: Save = (changes) => change(() => postJSON<Org>("v1/org/settings", changes, WORKSPACE), "Saved. The assistant uses it now.");
  const groups = GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => allowed.includes(i.id)) }));
  return (
    <ConsoleShell state={state} groups={groups} view={view} open={open} title={TITLES[view]} waiting="Opening the workspace."
      top={<div className={c.switcher}><b>{org.name}</b><span>{KIND_LABEL[org.kind]}, {org.city}. You are {org.role}.</span></div>} foot={<Leave />}>
      {view === "setup" && <Overview org={org} open={open} />}
      {view === "connections" && <ConnectionsPage />}
      {view === "documents" && <DocumentsPage org={org} />}
      {view === "brand" && <Brand key={`${org.accent}${org.greeting}`} org={org} busy={busy} save={save} />}
      {view === "agents" && <Agents org={org} busy={busy} save={save} />}
      {view === "website" && <WebsitePage />}
      {view === "people" && <PeoplePage org={org} />}
      {view === "patients" && <PatientsPage org={org} />}
      {view === "reports" && <ReportsPanel org={org} />}
      {view === "requests" && <RequestsPage />}
      {view === "apps" && <AppsPage />}
      {view === "analytics" && <Dashboard org={org.id} client />}
      {view === "orgreport" && <WorkReports org={org} />}
      {view === "usage" && <UsagePage />}
      {org.customised && (view === "brand" || view === "agents") && (
        <button type="button" className={c.quiet} disabled={busy} onClick={() => void change(() => delJSON<Org>("v1/org/settings", WORKSPACE), "Back to the start values.")}>Undo all changes</button>
      )}
    </ConsoleShell>
  );
}

function Overview({ org, open }: { org: Org; open: (view: View) => void }) {
  const links = useLoad<Connections>("v1/org/connections", WORKSPACE).data;
  const docs = useLoad<{ documents: { status: string }[] }>("v1/org/documents", WORKSPACE).data;
  const patients = useLoad<{ patients: unknown[] }>("v1/org/patients", WORKSPACE).data;
  const manage = canManage(org);
  const on = (kind: string) => links?.connections.find((x) => x.kind === kind && x.enabled)?.name;
  const approved = docs?.documents.filter((d) => d.status === "approved").length;
  const service = (kind: string, without: string) => (links ? (on(kind) ? `On: ${on(kind)}.` : without) : "Reading…");
  const steps: { title: string; text: string; go: View; label: string; show: boolean }[] = [
    { title: "AI model", text: service("ai", "Off. The fixed answer engine works without a model."), go: "connections", label: "Open connections", show: manage },
    { title: "Hospital records", text: service("records", "Off. The assistant has no patient records."), go: "connections", label: "Open connections", show: manage },
    { title: "Documents", text: docs ? `${approved} approved, ${docs.documents.length - (approved ?? 0)} waiting.` : "Reading…", go: "documents", label: "Open documents", show: true },
    { title: "Patients", text: patients ? `${patients.patients.length} attached to a hospital record.` : "Reading…", go: "patients", label: "Open patients", show: true },
    { title: "Requests", text: "Refills and care requests that wait for your team.", go: "requests", label: "Open requests", show: true },
  ];
  return <ol className={c.setup}>{steps.filter((x) => x.show).map((x) => <li key={x.title}><div><h3>{x.title}</h3><p>{x.text}</p></div><button type="button" onClick={() => open(x.go)}>{x.label}</button></li>)}</ol>;
}
