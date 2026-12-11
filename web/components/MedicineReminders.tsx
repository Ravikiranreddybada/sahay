"use client";
import { useCallback, useEffect, useState } from "react";
import { delJSON, getJSON, postJSON } from "@/lib/api";

type Dose = { time: string; status: "due" | "later" | "taken" | "skipped" };
type Reminder = { id: string; medicine: string; refill_on: string | null; listed: boolean; refill_due: boolean; today: Dose[] };

const day = (iso: string) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const LABEL = { due: "due", later: "later today", taken: "taken", skipped: "skipped" };

/** Dose and refill reminders for one person. The times are the person's choice, and nothing is saved before "Yes". */
export function MedicineReminders({ user, member, medicines }: { user: string; member: string; medicines: string[] }) {
  const [rows, setRows] = useState<Reminder[]>([]);
  const [medicine, setMedicine] = useState("");
  const [times, setTimes] = useState(["08:00"]);
  const [refill, setRefill] = useState("");
  const [asking, setAsking] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(
    () => getJSON<{ reminders: Reminder[] }>(`v1/me/med-reminders?member=${encodeURIComponent(member)}`, user).then((r) => setRows(r.reminders)),
    [user, member],
  );
  useEffect(() => {
    setRows([]); setErr(null); setAsking(false); setMedicine(""); setTimes(["08:00"]); setRefill("");
    load().catch((e) => setErr(String(e.message)));
  }, [load]);

  const run = (action: () => Promise<unknown>) => {
    setErr(null);
    action().then(load).catch((e) => setErr(String(e.message)));
  };
  const chosen = medicine || medicines[0] || "";

  return (
    <section className="block" aria-label="Medicine reminders">
      <h3 className="section-head">Reminders</h3>
      <p className="muted">Shown here when you open the app. Nothing is sent to your phone. Choose the times your doctor or pharmacist gave you.</p>
      {err && <div className="err" role="alert">{err}</div>}
      {rows.map((r) => (
        <div key={r.id} className="review">
          <p><strong>{r.medicine}</strong>{!r.listed && <span className="warn"> · no longer on the current list</span>}</p>
          {r.refill_due && <p className="notice" role="status">Refill by {day(r.refill_on!)}.</p>}
          {r.today.map((d) => (
            <div key={d.time} className="row">
              <span className="mono">{d.time}</span> <span>{LABEL[d.status]}</span>
              {d.status !== "taken" && <button className="btn ghost" onClick={() => run(() => postJSON(`v1/me/med-reminders/${r.id}/doses`, { time: d.time, status: "taken" }, user))}>Taken at {d.time}</button>}
              {d.status !== "skipped" && d.status !== "taken" && <button className="btn ghost" onClick={() => run(() => postJSON(`v1/me/med-reminders/${r.id}/doses`, { time: d.time, status: "skipped" }, user))}>Skip {d.time}</button>}
            </div>
          ))}
          {r.refill_on && !r.refill_due && <p className="muted">Refill date {day(r.refill_on)}.</p>}
          <button className="btn ghost" onClick={() => run(() => delJSON(`v1/me/med-reminders/${r.id}`, user))}>Stop reminding</button>
        </div>
      ))}

      {!!medicines.length && (
        <form className="row" onSubmit={(e) => { e.preventDefault(); setAsking(true); }} onChange={() => setAsking(false)}>
          <label>Medicine <select className="cell-input" value={chosen} onChange={(e) => setMedicine(e.target.value)}>{medicines.map((m) => <option key={m}>{m}</option>)}</select></label>
          {times.map((t, i) => (
            <label key={i}>Time {i + 1} <input className="cell-input" type="time" required value={t} onChange={(e) => setTimes(times.map((x, j) => (j === i ? e.target.value : x)))} /></label>
          ))}
          {times.length < 6 && <button type="button" className="btn ghost" onClick={() => { setTimes([...times, "20:00"]); setAsking(false); }}>Add a time</button>}
          <label>Refill date (optional) <input className="cell-input" type="date" value={refill} onChange={(e) => setRefill(e.target.value)} /></label>
          <button className="btn">Set reminder</button>
        </form>
      )}
      {asking && (
        <div className="notice" role="group" aria-label="Confirm reminder">
          <p>Remind for <strong>{chosen}</strong> every day at {[...times].sort().join(", ")}{refill && `, refill by ${day(refill)}`}?</p>
          <button className="btn primary" onClick={() => { setAsking(false); run(() => postJSON("v1/me/med-reminders", { member, medicine: chosen, times, refill_on: refill || null, confirm: true }, user).then(() => { setTimes(["08:00"]); setRefill(""); })); }}>Yes, remind me</button>
          <button className="btn ghost" onClick={() => setAsking(false)}>Not now</button>
        </div>
      )}
    </section>
  );
}
