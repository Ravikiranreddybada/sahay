"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import Clover, { Activity, Arrow as Plug, Book, ChatIcon as Inbox, Check, Gauge, Panel as BrandIcon, Person, Sheet } from "@/components/Icons";
import { delJSON, inOrg, postJSON } from "@/lib/api";
import { demoLink, KIND_LABEL, ORGS, orgById, type Org } from "@/lib/orgs";
import { Walk } from "@/components/site/Walk";
import { ConnectionsPanel } from "./ConnectionsPanel";
import { Dashboard } from "./Dashboard";
import { Agents, Brand, KnowledgePanel, Requests, type Save } from "./Panels";
import { ReportsPanel } from "./ReportsPanel";
import { useLoad } from "./useLoad";
import s from "./console.module.css";

type View = "setup" | "brand" | "agents" | "knowledge" | "connections" | "reports" | "requests" | "analytics";
const GROUPS: { title: string; items: { id: View; label: string; icon: typeof Check }[] }[] = [
  { title: "Set up", items: [{ id: "setup", label: "Overview", icon: Check }, { id: "brand", label: "Brand", icon: BrandIcon }, { id: "agents", label: "Agents", icon: Person }, { id: "knowledge", label: "Knowledge", icon: Book }, { id: "connections", label: "Connections", icon: Plug }] },
  { title: "Run", items: [{ id: "reports", label: "Reports", icon: Sheet }, { id: "requests", label: "Requests", icon: Inbox }, { id: "analytics", label: "Analytics", icon: Gauge }] },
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
};

const isView = (v: string | undefined): v is View => !!v && v in TITLES;
type Start = { view?: string; walk?: string };

export function Console({ start, view, walk }: Start & { start?: string }) {
  const [orgId, setOrgId] = useState(orgById(start).id);
  return <Workspace key={orgId} orgId={orgId} onSwitch={setOrgId} view={view} walk={walk} />;
}

function Workspace({ orgId, onSwitch, view: first, walk }: Start & { orgId: string; onSwitch: (id: string) => void }) {
  const as = inOrg("ops", orgId);
  const loaded = useLoad<Org>("v1/org", as);
  const [org, setOrg] = useState<Org>(orgById(orgId));
  const [view, setView] = useState<View>(isView(first) ? first : "setup");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ bad: boolean; text: string } | null>(null);
  useEffect(() => { if (loaded.data) setOrg(loaded.data); }, [loaded.data]);

  async function change(work: () => Promise<Org>, done: string): Promise<boolean> {
    setBusy(true);
    setMessage(null);
    try {
      setOrg(await work());
      setMessage({ bad: false, text: done });
      return true;
    } catch (e) {
      setMessage({ bad: true, text: e instanceof Error ? e.message : String(e) });
      return false;
    } finally {
      setBusy(false);
    }
  }
  const save: Save = (changes) => change(() => postJSON<Org>("v1/org/settings", changes, as), "Saved. The assistant uses it now.");
  const open = (next: View) => { setView(next); setMessage(null); };
  const ready = !!loaded.data;
  const [title, lead] = TITLES[view];

  return (
    <div className={s.root} style={{ "--org": org.accent_hex } as React.CSSProperties}>
      <a href="#console-main" className={s.skip}>Skip to content</a>
      <aside className={s.side}>
        <Link href="/" className={s.logo} aria-label="Sahay home"><Clover size={24} /> Sahay <span>console</span></Link>
        <label className={s.switcher}>Workspace
          <select value={orgId} onChange={(e) => onSwitch(e.target.value)}>{ORGS.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}</select>
          <span>{KIND_LABEL[org.kind]}, {org.city}</span>
        </label>
        <nav aria-label="Console">
          {GROUPS.map((g) => (
            <div key={g.title}><h2>{g.title}</h2>
              <ul>{g.items.map(({ id, label, icon: Icon }) => <li key={id}><button type="button" aria-current={view === id ? "page" : undefined} onClick={() => open(id)}><Icon size={18} /> {label}</button></li>)}</ul></div>
          ))}
        </nav>
        <p className={s.private}><Activity size={16} /> Only you see these changes. They are removed after a while.</p>
      </aside>
      <main id="console-main" className={s.main}>
        {walk && <div className={s.walk}><Walk org={orgId} at={walk} /></div>}
        <header><div><h1>{title}</h1><p>{lead}</p></div><Link className={s.open} href={demoLink(orgId)}>Open the assistant</Link></header>
        {loaded.error && <p className={s.error} role="alert">{loaded.error} <button type="button" onClick={loaded.reload}>Try again</button></p>}
        <p role="status" className={message ? (message.bad ? s.error : s.saved) : "sr-only"}>{message?.text ?? (ready ? "" : "Opening the workspace")}</p>
        {!ready && !loaded.error && <p className={s.muted}>Opening the workspace. The free server can need a minute to start.</p>}
        {ready && view === "setup" && <Setup org={org} open={open} />}
        {ready && view === "brand" && <Brand key={`${org.accent}${org.greeting}`} org={org} busy={busy} save={save} />}
        {ready && view === "agents" && <Agents org={org} busy={busy} save={save} />}
        {ready && view === "knowledge" && <KnowledgePanel org={org} />}
        {ready && view === "connections" && <ConnectionsPanel org={org} />}
        {ready && view === "reports" && <ReportsPanel org={org} />}
        {ready && view === "requests" && <Requests org={org} />}
        {ready && view === "analytics" && <Dashboard org={orgId} />}
        {ready && org.customised && (view === "setup" || view === "brand" || view === "agents") && (
          <button type="button" className={s.quiet} disabled={busy} onClick={() => void change(() => delJSON<Org>("v1/org/settings", as), "Back to the start values.")}>Undo all my changes</button>
        )}
      </main>
    </div>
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
