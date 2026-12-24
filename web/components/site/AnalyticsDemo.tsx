"use client";
import { useState } from "react";
import { Dashboard } from "@/components/console/Dashboard";
import { ORGS } from "@/lib/orgs";
import s from "./site.module.css";

export function AnalyticsDemo() {
  const [org, setOrg] = useState(ORGS[0].id);
  return (
    <>
      <div className={s.filter} role="group" aria-label="Organisation" style={{ marginBottom: 28 }}>
        {ORGS.map((o) => <button key={o.id} type="button" aria-pressed={o.id === org} onClick={() => setOrg(o.id)}>{o.name}</button>)}
      </div>
      <Dashboard key={org} org={org} start="sample" />
    </>
  );
}
