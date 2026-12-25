"use client";
import Link from "next/link";
import { useState } from "react";
import { Check } from "@/components/Icons";
import { Pill } from "@/components/ui/Motion";
import { demoLink, KIND_LABEL, ORGS } from "@/lib/orgs";
import { handleTabKey } from "@/lib/tabKeys";
import s from "./home.module.css";

const DOCUMENTS: Record<string, string> = {
  sunrise: "Visiting, appointments, admission, billing and refills", greenleaf: "Visits, appointments and child vaccines",
  bluebell: "Test preparation, home collection and reports", harborline: "Claims, cover and service",
};

/** The same engine, set up four ways. */
export function OrgTabs() {
  const [id, setId] = useState(ORGS[0].id);
  const org = ORGS.find((o) => o.id === id)!;
  return (
    <div className={s.orgs} style={{ "--org": org.accent_hex } as React.CSSProperties}>
      <div className={s.orgList} role="tablist" aria-label="Demo organisations" aria-orientation="vertical" onKeyDown={(e) => handleTabKey(e, (i) => setId(ORGS[i].id))}>
        {ORGS.map((o) => (
          <button key={o.id} type="button" role="tab" id={`org-${o.id}`} aria-selected={o.id === id} aria-controls="org-panel" tabIndex={o.id === id ? 0 : -1}
            style={{ "--own": o.accent_hex } as React.CSSProperties} onClick={() => setId(o.id)}>
            {o.id === id && <Pill id="org-tab" className="pill-on deep" />}<span>{KIND_LABEL[o.kind]}</span><b>{o.name}</b>
          </button>
        ))}
      </div>
      <div className={s.orgPanel} role="tabpanel" id="org-panel" aria-labelledby={`org-${id}`}>
        <div className={s.orgTop}><h3>{org.name}</h3><p>{org.tagline}, {org.city}</p></div>
        <div className={s.orgBody}>
          <div>
            <h4>Agents</h4>
            <ul className={s.agentList}>
              {org.agents.map((a) => <li key={a.id} data-on={a.enabled}>{a.enabled ? <Check size={16} /> : <i aria-hidden />}{a.name}{!a.enabled && <span className={s.off}> (off)</span>}</li>)}
            </ul>
          </div>
          <div>
            <h4>Documents</h4><p>{DOCUMENTS[org.id]}, and ten MedlinePlus topics.</p>
            <h4>Ask this assistant</h4>
            <ul className={s.askList}>{org.prompts.slice(0, 3).map((q) => <li key={q}><Link href={demoLink(org.id, q)}>{q}</Link></li>)}</ul>
          </div>
        </div>
      </div>
    </div>
  );
}
