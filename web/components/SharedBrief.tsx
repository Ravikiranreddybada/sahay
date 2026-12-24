"use client";
import { attention } from "@/lib/labs";
import { useEffect, useState } from "react";

type Brief = {
  member: string; relation: string;
  appointment: { doctor: string; specialty: string; time: string } | null;
  medications: string[]; questions: string[]; note: string; coverage_note?: string;
  labs_to_discuss: { analyte: string; unit: string; latest_flag: string; change?: string; points: { value: number; date?: string }[] }[];
};

/** What the doctor sees. No sign-in: the token after "#" is the permission. */
export function SharedBrief() {
  const [data, setData] = useState<{ brief: Brief; expires_at: number } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    const token = window.location.hash.slice(1);
    if (!/^[A-Za-z0-9_-]{20,100}$/.test(token)) {
      setErr("This link is incomplete. Open the full link shared with you.");
      return;
    }
    fetch("/api/v1/briefs/open", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ token }), cache: "no-store" })
      .then((r) => (r.ok ? r.json().then(setData) : setErr(r.status === 429 ? "Too many tries. Wait a minute." : "This link is no longer available.")))
      .catch(() => setErr("Could not reach Sahay. Try again."));
  }, []);

  const b = data?.brief;
  return (
    <main className="page">
      <section className="sheet">
        <h1>Visit brief</h1>
        {err && <div className="err" role="alert">{err}</div>}
        {!b && !err && <p className="muted">Opening…</p>}
        {b && (
          <>
            <p>For <strong>{b.member}</strong>, shared by the family. This link works until {new Date(data.expires_at * 1000).toLocaleString("en-IN")}.</p>
            {b.appointment && <p>Appointment: {b.appointment.doctor}, {b.appointment.specialty} · {b.appointment.time}</p>}
            <h3>Current medicines</h3>
            <ul>{b.medications.map((m) => <li key={m}>{m}</li>)}</ul>
            <h3>Lab values to discuss</h3>
            {b.labs_to_discuss.length
              ? <ul>{b.labs_to_discuss.map((l) => <li key={l.analyte}>{l.analyte}: {l.points.at(-1)?.value} {l.unit}{attention(l.latest_flag) ? ` (${l.latest_flag})` : ""}{l.change ? ` · ${l.change}` : ""}</li>)}</ul>
              : <p className="muted">None out of range or rising on every report.</p>}
            <h3>Questions worth asking</h3>
            {b.questions.length ? <ol>{b.questions.map((q) => <li key={q}>{q}</li>)}</ol> : <p className="muted">Nothing in the records is flagged.</p>}
            {b.coverage_note && <p className="notice">{b.coverage_note}</p>}
            <p className="fineprint">{b.note} Made from records held in Sahay; it is not a medical record or advice. Demo data is made up.</p>
            <button className="btn" onClick={() => window.print()}>Print or save as PDF</button>
          </>
        )}
      </section>
    </main>
  );
}
