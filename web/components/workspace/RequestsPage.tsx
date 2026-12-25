"use client";
import { postJSON, WORKSPACE } from "@/lib/api";
import { reasonText, when } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { Say } from "./Parts";
import { MyAlerts } from "./MyAlerts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

type Queue = {
  refills: { request_id: string; medicine: string; status: string; created_at: number | string; patient?: string }[];
  care_requests: { ticket_id: string; priority: string; reason: string; status: string; created_at: number | string }[];
};
const OPEN = "waiting_for_pharmacist";
const words = (x: string) => x.replaceAll("_", " ");

export function RequestsPage() {
  const { data, error, busy, reload } = useLoad<Queue>("v1/org/queue", WORKSPACE);
  const action = useAction();
  const close = async (id: string, decision: "supplied" | "declined") => {
    if (await action.run(() => postJSON(`v1/org/queue/refills/${id}`, { decision }, WORKSPACE), `${id} is recorded as ${decision}.`)) reload();
  };
  return (
    <>
      <Say message={action.message} />
      <MyAlerts />
      <button type="button" className={c.quiet} onClick={reload} disabled={busy}>Refresh</button>
      {error && <p className={c.error} role="alert">{error}</p>}
      {!data && !error && <p className={c.muted} role="status">Reading the requests…</p>}
      <h2 className={c.sub}>Refill requests</h2>
      <p className={c.muted}>Sahay supplies nothing. Record here what your pharmacist decided.</p>
      {data && !data.refills.length && <p className={c.empty}>No refill requests.</p>}
      {!!data?.refills.length && (
        <ul className={s.list} aria-label="Refill requests">{data.refills.map((r) => (
          <li key={r.request_id}><div><b>{r.medicine}</b><p>{r.patient ?? "Patient without access"} · {r.request_id} · {when(r.created_at)} · {words(r.status)}</p></div>
            {r.status === OPEN && <div className={s.row}>
              <button type="button" className={c.primary} aria-label={`Supplied: ${r.request_id}`} disabled={action.busy} onClick={() => void close(r.request_id, "supplied")}>Supplied</button>
              <button type="button" className={c.quiet} aria-label={`Declined: ${r.request_id}`} disabled={action.busy} onClick={() => void close(r.request_id, "declined")}>Declined</button></div>}</li>))}</ul>
      )}
      <h2 className={c.sub}>Care requests</h2>
      {data && !data.care_requests.length && <p className={c.empty}>No care requests.</p>}
      {!!data?.care_requests.length && (
        <ul className={s.list} aria-label="Care requests">{data.care_requests.map((t) => (
          <li key={t.ticket_id}><div><b>{reasonText(t.reason)}</b><p>{t.ticket_id} · priority {t.priority} · {words(t.status)} · {when(t.created_at)}</p></div></li>))}</ul>
      )}
    </>
  );
}
