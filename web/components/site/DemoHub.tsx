"use client";
import Link from "next/link";
import { useState } from "react";
import { Arrow } from "@/components/Icons";
import { demoLink, orgById } from "@/lib/orgs";
import { SCENARIOS } from "@/lib/site";
import s from "./site.module.css";

const FILTERS = [["all", "All"], ["task", "Do a task"], ["answer", "Get an answer"], ["safety", "Safety"]] as const;

export function DemoHub() {
  const [type, setType] = useState<(typeof FILTERS)[number][0]>("all");
  const shown = SCENARIOS.filter((x) => type === "all" || x.type === type);
  return (
    <>
      <div className={s.filter} role="group" aria-label="Filter the demos">
        {FILTERS.map(([id, label]) => <button key={id} type="button" aria-pressed={type === id} onClick={() => setType(id)}>{label}</button>)}
      </div>
      <p className="sr-only" role="status">{shown.length} demos</p>
      <ul className={s.scenarios}>
        {shown.map((x, i) => {
          const org = orgById(x.org);
          return (
            <li key={x.id} data-lead={i === 0} style={{ "--org": org.accent_hex } as React.CSSProperties}>
              <h3>{x.title}</h3>
              <blockquote>“{x.ask}”</blockquote>
              <p>{x.watch}</p>
              <p className={s.where}>{org.name}</p>
              <Link className={s.run} href={demoLink(x.org, x.ask)} aria-label={`Run: ${x.title}`}>Run this demo <Arrow size={18} /></Link>
            </li>
          );
        })}
      </ul>
    </>
  );
}
