"use client";
import { attention } from "@/lib/labs";
import { DrillRow } from "./ui/DrillRow";
import { Pill } from "./ui/Motion";
import { Skeleton } from "./ui/Skeleton";
import { SectionNav } from "./ui/SectionNav";
import { readable, readableDate as fmtDate } from "@/lib/format";
import { handleTabKey } from "@/lib/tabKeys";
import { useEffect, useState } from "react";
import { Download, Erase } from "./Icons";
import { FamilyConsent } from "./FamilyConsent";
import { Onboarding } from "./Onboarding";
import { Upload } from "./Upload";
import { ConnectedApps } from "./ConnectedApps";
import { MedicineReminders } from "./MedicineReminders";
import { MemoryNotes } from "./MemoryNotes";
import { ShareBrief } from "./ShareBrief";
import { Stamp } from "./Stamp";
import { delJSON, getJSON, postJSON, ReauthRequiredError } from "@/lib/api";
import { signOutLocal } from "@/lib/account";
import type { Messages } from "@/lib/i18n";
import { persona } from "@/lib/personas";

type Member = { member: string; relation: string; consent?: "active" | "expired" | "none"; consent_scopes?: string[]; consent_expires?: string };
type Med = { name: string; molecules: string[]; strength: string | null; instructions: string; prescriber: string; specialty: string; started_on: string; resolved: boolean };
type Dup = { molecule: string; products: string[]; prescribers: string[] };
type Inter = { between: string[]; products: string[]; severity: "major" | "moderate"; effect: string; source: string };
type Point = { date: string; value: number; unit: string; lab: string; flag: string; reported_as?: string; conversion?: string };
type Trend = { analyte: string; unit: string; points: Point[]; reference_range: string | null; direction?: string; change?: string; steady_rise?: boolean; latest_flag: string | null; labs: string[] };
type Err = { error: string };
type Coverage = "known_interaction" | "known_none" | "unknown";
type Erasure = { threads_erased: number; traces_erased: number; complete: boolean; retry_queued: boolean; stores: { store: string; status: "erased" | "retained" | "failed" }[] };
type Overview = {
  medications: ({ member: string; medications: Med[]; stopped: string[]; duplicates: Dup[]; interactions: Inter[]; note: string; interaction_coverage: Coverage; coverage_note?: string; unchecked_medicines?: string[] } | Err);
  labs: ({ trends: Trend[]; note?: string } | Err);
  brief: ({ appointment: { doctor: string; specialty: string; time: string; mode: string } | null; questions: string[] } | Err);
};

const isErr = (x: unknown): x is Err => !!x && typeof x === "object" && "error" in x;
const FLAG: Record<string, string> = { high: "H", low: "L" };

export function Health({ user, demo, localAccount, copy, onHistoryErased }: { user: string; demo: boolean; localAccount: boolean; copy: Messages; onHistoryErased: () => void }) {
  const t = copy.health;
  const [members, setMembers] = useState<Member[]>([]);
  const [member, setMember] = useState<string>("self");
  const [overview, setOverview] = useState<{ member: string; revision: number; data: Overview } | null>(null);
  const [overviewError, setOverviewError] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rights, setRights] = useState<string | null>(null);
  const [confirmErase, setConfirmErase] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [reauth, setReauth] = useState(false);
  const [consentChanges, setConsentChanges] = useState(0);

  useEffect(() => {
    let active = true;
    getJSON<{ members: Member[] }>("v1/health/members", user)
      .then((r) => { if (active) setMembers(r.members); })
      .catch((e) => { if (active) setErr(String(e.message)); });
    return () => { active = false; };
  }, [user, consentChanges]);
  useEffect(() => {
    let active = true;
    setOverviewError(null);
    const q = member === "self" ? "" : `?member=${encodeURIComponent(member)}`;
    getJSON<Overview>(`v1/health/overview${q}`, user)
      .then((data) => { if (active) setOverview({ member, revision: consentChanges, data }); })
      .catch((e) => { if (active) setOverviewError(String(e.message)); });
    return () => { active = false; };
  }, [user, member, consentChanges]);

  async function exportRecords(format: "data" | "fhir") {
    setErr(null);
    setRights(null);
    try {
      const records = await getJSON<Record<string, unknown>>(`v1/me/${format}`, user);
      const fhir = format === "fhir";
      const url = URL.createObjectURL(new Blob([JSON.stringify(records, null, 2)], { type: fhir ? "application/fhir+json" : "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = fhir ? "sahay-records.fhir.json" : "sahay-my-data.json";
      document.body.append(link);
      link.click();
      link.remove();
      // Give the browser time to consume the Blob before releasing it.
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setRights(fhir ? "Your FHIR export is ready." : "Your data export is ready.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }
  async function erase() {
    setErr(null);
    setReauth(false);
    try {
      const r = await delJSON<Erasure>("v1/me/history", user);
      onHistoryErased();
      setRights(`Erased ${r.threads_erased} conversation thread(s) and ${r.traces_erased} trace(s). Orders, claims and medical records stay (legal retention).`);
      if (!r.complete) {
        const failed = r.stores.filter((s) => s.status === "failed").map((s) => s.store.replace(/_/g, " ")).join(", ");
        setErr(`Not everything was erased: ${failed}. ${r.retry_queued ? "It will be retried automatically." : "Please try again."}`);
      }
    } catch (e) {
      if (e instanceof ReauthRequiredError) setReauth(true);
      else setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setConfirmErase(false);
    }
  }
  async function deleteAccount() {
    setErr(null);
    setReauth(false);
    try {
      await delJSON("v1/me/account", user);
      signOutLocal();
      window.location.assign("/?account=deleted");
    } catch (e) {
      if (e instanceof ReauthRequiredError) setReauth(true);
      else setErr(e instanceof Error ? e.message : String(e));
      setConfirmDelete(false);
    }
  }

  const data = overview?.member === member && overview.revision === consentChanges ? overview.data : null;
  const meds = data && !isErr(data.medications) ? data.medications : null;
  const labs = data && !isErr(data.labs) ? data.labs : null;
  const brief = data && !isErr(data.brief) ? data.brief : null;
  const blocked = data && isErr(data.medications) ? data.medications.error : null;
  const sel = members.find((m) => (m.relation === "self" ? "self" : m.relation) === member);
  const me = demo ? persona(user) : null;
  // The one big number: the latest value that is out of range, else the one rising on every report.
  const lead = labs?.trends.find((t) => attention(t.latest_flag)) ?? labs?.trends.find((t) => t.steady_rise);
  const leadPt = lead?.points.at(-1);

  return (
    <div className="page report">
      <div className="report-sheet">
        <header className="report-head">
          <div>
            <h2>{t.title}</h2>
            <p className="sub">{t.description}</p>
          </div>
        </header>

        <dl className="patient-block">
          <div><dt>{t.requested}</dt><dd>{me ? me.name : t.signedIn}</dd></div>
          <div>
            <dt>{t.recordsOf}</dt>
            <dd>
              <span className="tabs inline" role="tablist" aria-label={t.recordsOf}
                onKeyDown={(event) => handleTabKey(event, (i) => setMember(members[i].relation === "self" ? "self" : members[i].relation))}>
                {!members.length && <span className="muted">{t.me}</span>}
                {members.map((m) => {
                  const key = m.relation === "self" ? "self" : m.relation;
                  return (
                    <button key={key} role="tab" className="tab" aria-selected={member === key} tabIndex={member === key ? 0 : -1} onClick={() => setMember(key)}>
                      {member === key && <Pill id="member" />}
                      {m.relation === "self" ? t.me : `${m.member} · ${m.relation}`}
                    </button>
                  );
                })}
              </span>
            </dd>
          </div>
          <div>
            <dt>{t.consent}</dt>
            <dd>
              {!sel || sel.relation === "self" ? <span className="muted">{t.ownRecord}</span>
                : sel.consent === "active" ? <span>Active until {fmtDate(sel.consent_expires!)} · <span className="muted">{sel.consent_scopes?.join(", ")}</span></span>
                : <Stamp tone="alarm" sub={sel.consent_expires ? `on ${fmtDate(sel.consent_expires)}` : undefined}>Consent {sel.consent}</Stamp>}
            </dd>
          </div>
        </dl>

        {overviewError && <div className="err" role="alert">{overviewError}</div>}
        <SectionNav label={t.sections} items={[
          ...(lead ? [["discuss", t.navFirst]] : []), ...(meds ? [["medicines", t.navMedicines], ["reminders", t.reminders], ["flags", t.navFlags]] : []),
          ...(labs ? [["labs", t.navLabs]] : []), ...(brief ? [["visit", t.visit]] : []),
          ["upload", t.addRecord], ["sharing", t.sharing], ["data", t.yourData],
        ] as [string, string][]} />
        {!data && !overviewError && <section className="block"><Skeleton label={t.loading} lines={8} /></section>}
        {blocked && (
          <section className="closed" role={sel && sel.relation !== "self" ? "alert" : "status"}>
            {sel && sel.relation !== "self" && <Stamp tone="alarm">{t.accessClosed}</Stamp>}
            <p>{blocked}</p>
          </section>
        )}

        {lead && leadPt && (
          <section className="lead" id="discuss">
            <span className="label">{t.discuss}</span>
            <p className="lead-value">
              <span className="lead-name">{lead.analyte}</span>
              <span className="big">{leadPt.value}<small>{leadPt.unit}</small></span>
              {FLAG[leadPt.flag] && <span className="flag-letter">{FLAG[leadPt.flag]}</span>}
            </p>
            <p className="lead-note">{lead.steady_rise ? "Higher on every report. " : ""}{readable(lead.change ?? "")}. Reference range {lead.reference_range}.</p>
          </section>
        )}

        {meds && (
          <section className="block" id="medicines">
            <h3 className="section-head">{t.medicines}</h3>
            <div className="table-scroll" role="region" aria-label={t.medicines} tabIndex={0}>
              <table className="table">
                <thead><tr><th>{t.product}</th><th>{t.ingredients}</th><th>{t.instructions}</th><th>{t.prescriber}</th></tr></thead>
                <tbody>
                  {meds.medications.map((m) => (
                    <tr key={m.name}>
                      <td><b>{m.name}</b><span className="cell-sub mono">{m.strength}</span></td>
                      <td>{m.molecules.length ? m.molecules.map((x) => {
                        const dup = meds.duplicates.some((d) => d.molecule === x);
                        return <span key={x} className={`mol${dup ? " dup" : ""}`} title={dup ? "Also in another product on this list" : undefined}>{x}{dup && <sup>2×</sup>}</span>;
                      }) : <span className="warn">not in database</span>}</td>
                      <td>{m.instructions}</td>
                      <td>{m.prescriber}<span className="cell-sub">{m.specialty}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!!meds.stopped.length && <p className="muted small">Stopped: {meds.stopped.join(", ")}</p>}
          </section>
        )}

        {meds && <div id="reminders" className="anchor"><MedicineReminders key={member} user={user} member={member} medicines={meds.medications.map((m) => m.name)} /></div>}

        {meds && (
          <section className="block" id="flags">
            <h3 className="section-head">{t.flags}</h3>
            {!meds.duplicates.length && !meds.interactions.length && <p className="muted">None recorded. That is not a safety verdict.</p>}
            {meds.coverage_note && (
              <p className="notice" role="status">
                <b>Interaction coverage unknown.</b> {meds.coverage_note}
                {!!meds.unchecked_medicines?.length && <> Not checked: {meds.unchecked_medicines.join(", ")}.</>}
              </p>
            )}
            {meds.interaction_coverage === "known_none" && <p className="muted">Every pair on this list is recorded as having no known interaction. That is not a safety verdict.</p>}
            <ul className="flags">
              {meds.interactions.map((i) => (
                <li key={i.between.join()} className={`flagrow ${i.severity}`}>
                  <span className="flag-kind">{i.severity} interaction</span>
                  <div>
                    <p><b>{i.products[0]} + {i.products[1]}</b>: {i.effect}.</p>
                    <p className="muted small">Source: {i.source}</p>
                  </div>
                </li>
              ))}
              {meds.duplicates.map((d) => (
                <li key={d.molecule} className="flagrow dup">
                  <span className="flag-kind">same medicine twice</span>
                  <div><p><b>{d.molecule}</b> is in {d.products.join(" and ")}, from {d.prescribers.join(" and ")}.</p></div>
                </li>
              ))}
            </ul>
            <p className="fineprint">{meds.note}</p>
          </section>
        )}

        {labs && (
          <section className="block" id="labs">
            <h3 className="section-head">{t.labs}</h3>
            {labs.note && <p className="muted">{labs.note}</p>}
            {!!labs.trends.length && (
              <div className="table-scroll" role="region" aria-label={t.labs} tabIndex={0}>
                <table className="table labs">
                  <thead><tr><th>{t.test}</th><th className="num">{t.latest}</th><th>{t.flag}</th><th>{t.reference}</th><th>{t.trend}</th><th>{t.reported}</th></tr></thead>
                  <tbody>
                    {labs.trends.map((t) => {
                      const last = t.points.at(-1)!;
                      return (
                        <DrillRow key={t.analyte} span={6} name={<b>{t.analyte}</b>} sub={<>{t.direction}{t.steady_rise ? " on every report" : ""}</>} cells={<>
                          <td className="num nowrap"><b className={FLAG[last.flag] ? "out" : ""}>{last.value}</b> <span className="muted">{t.unit}</span></td>
                          <td>{FLAG[last.flag] ? <span className="flag-letter">{FLAG[last.flag]}</span> : <span className="muted">—</span>}</td>
                          <td className="mono small">{t.reference_range ?? "n/a"}</td>
                          <td><Spark t={t} /></td>
                          <td className="small">{t.labs.join(", ")}</td>
                        </>}>
                          <ol className="points">
                            {[...t.points].reverse().map((p) => (
                              <li key={p.date + p.lab}>
                                <span>{fmtDate(p.date)}</span>
                                <b className={FLAG[p.flag] ? "out" : ""}>{p.value} {p.unit}</b>
                                <span className="muted">{p.lab}{p.reported_as && <> · {copy.health.reportedAs} {p.reported_as}. {p.conversion}</>}</span>
                              </li>
                            ))}
                          </ol>
                        </DrillRow>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {brief && (
          <section className="block brief" id="visit">
            <h3 className="section-head">{t.visit}</h3>
            {brief.appointment
              ? <p className="appt"><b>{brief.appointment.doctor}</b>, {brief.appointment.specialty} · {brief.appointment.time} · {brief.appointment.mode.replace("_", " ")}</p>
              : <p className="muted">{t.noVisit}</p>}
            {brief.questions.length ? (
              <>
                <p className="muted small">{t.questions}</p>
                <ol className="questions">{brief.questions.map((q) => <li key={q}>{readable(q)}</li>)}</ol>
              </>
            ) : <p className="muted">{t.nothing}</p>}
            <ShareBrief key={member} user={user} member={member} />
          </section>
        )}
        <div id="upload" className="anchor">
        <Upload key={user} user={user} onSaved={() => setConsentChanges((n) => n + 1)} />
        {localAccount && /^M\d{6}$/.test(user) && <Onboarding user={user} empty={!members.some((m) => m.relation !== "self")} onChange={() => { setErr(null); setConsentChanges((n) => n + 1); }} />}
        </div>
        <div id="sharing" className="anchor">
        <FamilyConsent user={user} onChange={() => setConsentChanges((n) => n + 1)} />
        <MemoryNotes user={user} />
        <ConnectedApps user={user} />
        </div>
        <section className="block" id="data" aria-label={t.yourData}>
          <h3 className="section-head">{t.yourData}</h3>
          <p className="muted">{t.yourDataNote}</p>
        <div className="report-actions">
          <button className="btn" onClick={() => exportRecords("data")}><Download size={16} />{t.download}</button>
          <button className="btn" onClick={() => exportRecords("fhir")}><Download size={16} />{t.fhir}</button>
          {confirmErase ? (
            <span className="row">
              <button className="btn danger" onClick={erase}>{t.erase}</button>
              <button className="btn ghost" onClick={() => setConfirmErase(false)}>{t.keep}</button>
            </span>
          ) : <button className="btn" onClick={() => setConfirmErase(true)}><Erase size={16} />{t.erase}</button>}
          {localAccount && (confirmDelete ? (
            <span className="row">
              <button className="btn danger" onClick={deleteAccount}>{t.deleteConfirm}</button>
              <button className="btn ghost" onClick={() => setConfirmDelete(false)}>{t.keep}</button>
            </span>
          ) : <button className="btn" onClick={() => setConfirmDelete(true)}>{t.delete}</button>)}
        </div>
          {rights && <p className="notice" role="status">{rights}</p>}
          {reauth && <p className="notice" role="alert">Please <a href="/auth/login?reauth=1">sign in again</a> to confirm it is you, then try again.</p>}
          {err && <div className="err" role="alert">{err}</div>}
        </section>
        <p className="fineprint report-foot">{demo ? t.demo : t.scope}</p>
      </div>
    </div>
  );
}

/** Small trend line with the reference band behind it. Out-of-range points are filled red; converted points are ringed. */
function Spark({ t }: { t: Trend }) {
  const W = 168, H = 44, P = 6;
  const vals = t.points.map((p) => p.value);
  const range = t.reference_range?.match(/[\d.]+/g)?.map(Number) ?? [];
  const lo = t.reference_range?.startsWith("below") ? null : range[0] ?? null;
  const hi = t.reference_range?.startsWith("below") ? range[0] : t.reference_range?.startsWith("above") ? null : range[1] ?? null;
  const all = [...vals, ...(lo != null ? [lo] : []), ...(hi != null ? [hi] : [])];
  const min = Math.min(...all) * 0.96, max = Math.max(...all) * 1.04;
  const x = (i: number) => P + (vals.length === 1 ? (W - 2 * P) / 2 : (i * (W - 2 * P)) / (vals.length - 1));
  const y = (v: number) => H - P - ((v - min) / (max - min || 1)) * (H - 2 * P);
  const bandTop = y(hi ?? max), bandBot = y(lo ?? min);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} className="spark" role="img" aria-label={`${t.analyte}: ${readable(t.change ?? "")}`}>
      <rect x={P} y={bandTop} width={W - 2 * P} height={Math.max(0, bandBot - bandTop)} className="band" />
      <polyline points={vals.map((v, i) => `${x(i)},${y(v)}`).join(" ")} className="line" />
      {t.points.map((p, i) => (
        <circle key={p.date} cx={x(i)} cy={y(p.value)} r={3.5} className={`pt${FLAG[p.flag] ? " out" : ""}${p.reported_as ? " converted" : ""}`}>
          <title>{`${p.value} ${p.unit} · ${fmtDate(p.date)} · ${p.lab}${p.reported_as ? ` · reported as ${p.reported_as}` : ""}`}</title>
        </circle>
      ))}
    </svg>
  );
}
