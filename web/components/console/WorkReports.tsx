"use client";
import { useState } from "react";
import { delJSON, postJSON, saveFile } from "@/lib/api";
import type { Org } from "@/lib/orgs";
import { canManage, change, consoleAs, dayText, when, type WorkReport, type WorkReports as List } from "@/lib/workspace";
import { Remove, Say } from "@/components/workspace/Parts";
import { useAction } from "@/components/workspace/useAction";
import { useLoad } from "./useLoad";
import { Bars } from "./Dashboard";
import s from "./console.module.css";
import w from "@/components/workspace/workspace.module.css";

const HOME = "v1/org/work-reports";
const PERIOD = { week: "week", month: "month" } as const;
const WORK: [keyof WorkReport["work"], string][] = [
  ["refills_asked", "Refills asked in this period"], ["refills_waiting_now", "Refills that wait now"],
  ["patients_with_access", "Patients with access"], ["documents_approved", "Approved documents"],
];

/** Reports about the organisation's own work: numbers only, no patient. The demo shows one sample. */
export function WorkReports({ org }: { org: Org }) {
  const as = consoleAs(org), manage = !!org.live && canManage(org);
  const { data, error, reload } = useLoad<List>(HOME, as);
  const [chosen, setChosen] = useState<string | null>(null);
  const action = useAction();
  const make = async (every: "week" | "month") => {
    if (await action.run(async () => setChosen((await postJSON<{ report_id: string }>(HOME, { every }, as)).report_id), `The report for the last whole ${PERIOD[every]} is ready.`)) reload();
  };
  if (error) return <p className={s.error} role="alert">{error}</p>;
  if (!data) return <p className={s.muted} role="status">Reading the reports…</p>;
  const shown = chosen ?? data.reports[0]?.report_id;
  return (
    <>
      <div data-noprint>
        <Say message={action.message} />
        {manage && <div className={w.row}>
          <button type="button" className={s.primary} disabled={action.busy} onClick={() => void make("week")}>Report the last week</button>
          <button type="button" className={s.quiet} disabled={action.busy} onClick={() => void make("month")}>Report the last month</button>
        </div>}
        {!data.reports.length && <p className={s.empty}>No report yet.{manage ? " Make one for the last whole week or month." : " An owner or an admin can make one."}</p>}
        {data.reports.length > 1 && <label className={s.field}>Report
          <select value={shown} onChange={(e) => setChosen(e.target.value)}>{data.reports.map((r) => <option key={r.report_id} value={r.report_id}>{r.every === "week" ? "Week" : "Month"}: {dayText(r.first_day)} to {dayText(r.last_day)}</option>)}</select></label>}
      </div>
      {shown && <One key={shown} id={shown} as={as} />}
      {manage && <Schedules list={data} as={as} onChange={reload} />}
    </>
  );
}

function One({ id, as }: { id: string; as: string }) {
  const { data, error } = useLoad<WorkReport>(`${HOME}/${id}`, as);
  const file = useAction();
  if (error) return <p className={s.error} role="alert">{error}</p>;
  if (!data) return <p className={s.muted} role="status">Reading the report…</p>;
  const { chats, before } = data;
  const cards: [string, number, number | undefined][] = [
    ["Questions", chats.questions, before?.questions], ["Answered", chats.answered, before?.answered],
    ["Sent to a person", chats.to_a_person, before?.to_a_person], ["Not known", chats.not_known, before?.not_known],
  ];
  return (
    <article className={s.dash} aria-label={`${data.organisation}, ${data.period}`}>
      <h2 className={s.sub}>{data.organisation}: {data.period}</h2>
      {data.sample && <p className={s.sample}><strong>Sample data.</strong> These numbers are generated. They do not measure Sahay.</p>}
      <dl className={s.stats}>{cards.map(([label, now, then]) => <div key={label}><dt>{label}</dt><dd>{now}</dd><dd>{change(now, then, data.every)}</dd></div>)}</dl>
      <div className={s.charts}>
        <Bars title="What people asked about" unit="questions" rows={data.topics.map((t) => ({ label: t.label, value: t.questions }))} />
        <figure><figcaption><h3>Work</h3></figcaption>
          <table className={s.table}><caption className="sr-only">Work</caption><tbody>
            {WORK.map(([key, label]) => <tr key={key}><th scope="row">{label}</th><td>{data.work[key]}</td></tr>)}
            <tr><th scope="row">Conversations</th><td>{chats.conversations}</td></tr>
            <tr><th scope="row">Emergencies</th><td>{chats.emergencies}</td></tr>
          </tbody></table></figure>
      </div>
      {data.notes.map((n) => <p key={n} className={s.muted}>{n}</p>)}
      <div className={w.row} data-noprint>
        <button type="button" className={s.quiet} onClick={() => window.print()}>Print or save as PDF</button>
        <button type="button" className={s.quiet} disabled={file.busy} onClick={() => void file.run(() => saveFile(`${HOME}/${id}/csv`, as, `sahay-report-${data.first_day}-to-${data.last_day}.csv`), "The file is in your downloads.")}>Download the numbers (CSV)</button>
        <Say message={file.message} />
      </div>
    </article>
  );
}

function Schedules({ list, as, onChange }: { list: List; as: string; onChange: () => void }) {
  const [every, setEvery] = useState<"week" | "month">("week");
  const [who, setWho] = useState<"me" | "managers">("me");
  const action = useAction();
  const run = async (work: () => Promise<unknown>, done: string) => { if (await action.run(work, done)) onChange(); };
  return (
    <section aria-labelledby="by-mail" data-noprint>
      <h2 id="by-mail" className={s.sub}>Send it by e-mail</h2>
      {!list.email_ready && <p className={s.muted}>E-mail is not set up on this server, so a new schedule is not possible yet.</p>}
      <Say message={action.message} />
      {!!list.schedules.length && <ul className={w.list} aria-label="Your schedules">{list.schedules.map((x) => (
        <li key={x.id}><div><b>Every {x.every}</b><p>To {x.who === "me" ? "you" : "all owners and admins"}. {x.ran_at ? `Last run: ${when(x.ran_at)}.` : "It has not run yet."}</p></div>
          <Remove label="Stop" what={`report every ${x.every}`} busy={action.busy} onRemove={() => void run(() => delJSON(`${HOME}/schedules/${x.id}`, as), "The schedule is stopped.")} /></li>))}</ul>}
      {list.email_ready && <form className={w.form} onSubmit={(e) => { e.preventDefault(); void run(() => postJSON(`${HOME}/schedules`, { every, who }, as), "Saved. The first e-mail comes after the next whole period."); }}>
        <label className={s.field}>How often<select value={every} onChange={(e) => setEvery(e.target.value as "week" | "month")}><option value="week">Every Monday morning</option><option value="month">On the first day of each month</option></select></label>
        <label className={s.field}>Who gets it<select value={who} onChange={(e) => setWho(e.target.value as "me" | "managers")}><option value="me">Only me</option><option value="managers">All owners and admins</option></select>
          <span>The e-mail has a link. The numbers show only after sign-in.</span></label>
        <button type="submit" className={s.primary} disabled={action.busy}>Save the schedule</button>
      </form>}
    </section>
  );
}
