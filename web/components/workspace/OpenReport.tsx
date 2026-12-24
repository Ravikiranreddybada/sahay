"use client";
import { useEffect, useState } from "react";
import { ReportSheet } from "@/components/console/ReportSheet";
import type { Report } from "@/lib/reports";
import { readJoinToken, when } from "@/lib/workspace";
import { Field } from "./Parts";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

const BUSY = "Too many tries. Wait one minute, then try again.";
const DOWN = "Sahay did not answer. Check your connection and try again.";

/** For the person who got a report link. No sign-in: the link and the birth date open the report together. */
export function OpenReport() {
  const [token, setToken] = useState<string | null | undefined>(undefined);
  const [born, setBorn] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<(Report & { expires_at: number }) | null>(null);
  useEffect(() => { setToken(readJoinToken(window.location.hash)); }, []);

  async function open() {
    setBusy(true);
    setError(null);
    try {
      const r = await fetch("/api/v1/report-links/open", {
        method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ token, birth_date: born }), cache: "no-store",
      });
      const body = await r.json().catch(() => null);
      if (r.ok) setReport(body);
      else setError(r.status === 429 ? BUSY : typeof body?.detail === "string" ? body.detail : DOWN);
    } catch {
      setError(DOWN);
    } finally {
      setBusy(false);
    }
  }

  if (report) return (
    <main className={s.opened}>
      <div className={s.row} data-noprint>
        <button type="button" className={c.primary} onClick={() => window.print()}>Print or save as PDF</button>
        <span>This link works until {when(report.expires_at)}.</span>
      </div>
      <ReportSheet report={report} head={report.letterhead} />
    </main>
  );
  return (
    <main className={s.door}>
      <div>
        <h1>Open your report</h1>
        {token === undefined && <p role="status">Reading the link…</p>}
        {token === null && <p>This link is not complete. Open the full link in the message that you received.</p>}
        {token && (
          <form className={s.form} onSubmit={(e) => { e.preventDefault(); void open(); }}>
            <p>Type the birth date of the patient. It proves that the report is for you.</p>
            <Field label="Birth date" type="date" value={born} required min="1900-01-01" max={new Date().toLocaleDateString("en-CA")} onChange={(e) => setBorn(e.target.value)} />
            {error && <p className={s.bad} role="alert">{error}</p>}
            <button type="submit" className={c.primary} disabled={busy || !born}>{busy ? "Opening…" : "Open the report"}</button>
          </form>
        )}
        <p>In an emergency, call 112.</p>
      </div>
    </main>
  );
}
