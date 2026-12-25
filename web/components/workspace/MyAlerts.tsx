"use client";
import { postJSON, WORKSPACE } from "@/lib/api";
import type { AlertLevel } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { Say } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

const DONE: Record<AlertLevel, string> = { off: "You get no e-mail about requests.", urgent: "You get an e-mail about each emergency.", all: "You get an e-mail about each request." };

/** Each staff member chooses for themself. The e-mail says that something waits, not who or what. */
export function MyAlerts() {
  const { data, error, reload } = useLoad<{ level: AlertLevel; email_ready: boolean }>("v1/org/alerts", WORKSPACE);
  const action = useAction();
  const pick = async (level: AlertLevel) => { if (await action.run(() => postJSON("v1/org/alerts", { level }, WORKSPACE), DONE[level])) reload(); };
  if (error) return <p className={c.error} role="alert">{error}</p>;
  if (!data) return null;
  return (
    <div className={s.form}>
      <Say message={action.message} />
      <label className={c.field}>E-mail me about
        <select value={data.level} disabled={action.busy || (!data.email_ready && data.level === "off")} onChange={(e) => void pick(e.target.value as AlertLevel)}>
          <option value="off">Nothing</option><option value="urgent">Emergencies only</option><option value="all">Every new request</option>
        </select>
        <span>{data.email_ready ? "The e-mail has no patient name and no health detail. It is not an emergency service: keep looking at this page too." : "E-mail is not set up on this server."}</span></label>
    </div>
  );
}
