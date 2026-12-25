// What the pages of a live client share. The rules here only shape the screen: the API checks every right again.
import { inOrg, WORKSPACE, type As } from "./api";
import type { Org } from "./orgs";

export { WORKSPACE };

export type View = "setup" | "brand" | "agents" | "documents" | "connections" | "people" | "patients" | "reports" | "requests" | "apps" | "analytics" | "orgreport" | "usage" | "website";
const DAILY: View[] = ["setup", "documents", "patients", "reports", "requests", "apps", "analytics", "orgreport"];
const ALL: View[] = ["setup", "brand", "agents", "documents", "connections", "website", "people", "patients", "reports", "requests", "apps", "analytics", "orgreport", "usage"];

export function viewsFor(role: string | undefined): View[] {
  if (role === "owner" || role === "admin") return ALL;
  return role === "staff" ? DAILY : [];
}
export const canManage = (org: Org): boolean => org.role === "owner" || org.role === "admin";

/** The session of a console: the signed-in person of a live client, or this visitor's own demo copy. */
export const consoleAs = (org: Org): As => (org.live ? WORKSPACE : inOrg("ops", org.id));

// The token follows the "#", so it is never sent to a server and never stands in an access log.
export const joinLink = (origin: string, token: string): string => `${origin}/join#${token}`;
export const readJoinToken = (hash: string): string | null => /^#([\w-]{20,100})$/.exec(hash)?.[1] ?? null;
export const reportLink = (origin: string, token: string): string => `${origin}/report#${token}`;

/** What happened to an e-mail. "queued" means that the worker sends it; it does not mean that it arrived. */
export type MailState = "queued" | "simulated" | "failed" | "off";
export const mailText = (state: MailState): string => ({
  queued: "Sahay sends it now. You can also copy the link.", failed: "The e-mail could not be queued. Send the link yourself.",
  simulated: "E-mail is not set up on this server, so nothing was sent. Send the link yourself.", off: "Sahay did not send an e-mail. Send the link yourself.",
})[state];

export type FormField = { id: string; label: string; hint: string; choices: { id: string; name: string }[] };
export type Option = {
  id: string; name: string; what: string; sign_in: "api_key" | "signed_token" | "staff_sign_in" | "approval"; state: "ready" | "blocked"; note: string;
  key_optional: boolean; models: string[]; secret_name: string; fields: FormField[];
};
export type Group = { id: string; title: string; what: string; demo: string; options: Option[] };
export type Connection = {
  id: string; kind: string; provider: string; name: string; config: Record<string, string>; last4: string; has_key: boolean; enabled: boolean;
  test_status: "untested" | "passed" | "failed"; test_detail: string; tested_at: number | null; created_at: number;
};
export type Connections = { mode: "demo" | "live"; engine: string; groups: Group[]; connections: Connection[]; can_change: boolean; redirect: string };

/** The reason of a care request in words: "emergency:cardiac" becomes "Emergency: cardiac". */
export function reasonText(reason: string): string {
  const text = reason.replaceAll("_", " ").replace(/:\s*/g, ": ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Says if a key is saved. A private key and a short key are saved without a visible ending. */
export function savedKey(conn: Pick<Connection, "last4" | "has_key">): string {
  if (!conn.has_key) return "No key.";
  return conn.last4 ? `Key ends in ${conn.last4}.` : "The key is saved.";
}

export function blankForm(option: Option): Record<string, string> {
  const fields = Object.fromEntries(option.fields.map((f) => [f.id, f.choices[0]?.id ?? ""]));
  return option.models.length ? { ...fields, fast: option.models[0], smart: option.models[0] } : fields;
}

/** The name of the first field that is still empty, or null when the form can be sent. */
export function missingField(option: Option, form: Record<string, string>, secret: string): string | null {
  const empty = option.fields.find((f) => !form[f.id]?.trim());
  if (empty) return empty.label;
  return !secret.trim() && !option.key_optional ? option.secret_name : null;
}

export const when = (t: number | string): string =>
  new Date(typeof t === "number" ? t * 1000 : t).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
export const said = (e: unknown): string => (e instanceof Error ? e.message : String(e));

export type MyApps = { ai: boolean; apps: { id: string; provider: string; name: string; signed_in: boolean; may_write: boolean }[] };
export type AppAction = { id: string; app: string; title: string; args: Record<string, unknown>; not_from_you: string[]; expires_at: number };
export type AppAnswer = { answer: string; used: string[]; action: AppAction | null };
export type Turn = { role: "user" | "assistant"; text: string };

const LINE: Record<string, string> = {
  to: "To", cc: "Copy to", subject: "Subject", body: "Text", channel_id: "Slack channel", message: "Text", thread_ts: "Reply in thread", summary: "Title",
  startTime: "Start", endTime: "End", timeZone: "Time zone", location: "Place", description: "Notes", attendees: "Guests (they get an invitation)",
};
/** Every argument of a prepared action, in words. A name that is not known here is still shown, never hidden. */
export function actionLines(args: Record<string, unknown>): [string, string][] {
  const text = (v: unknown): string => Array.isArray(v) ? v.map(text).join(", ")
    : v && typeof v === "object" ? Object.values(v).map(text).join(" ") : String(v);
  return Object.entries(args).map(([name, value]) => [LINE[name] ?? name, text(value)]);
}
/** The last turns, short enough for the API. */
export const trimHistory = (turns: Turn[]): Turn[] => turns.slice(-8).map(({ role, text }) => ({ role, text: text.slice(0, 4000) }));
export function readAppReturn(search: string): { code: string; state: string } | null {
  const q = new URLSearchParams(search);
  const code = q.get("code"), state = q.get("state");
  return code && state && !q.get("error") ? { code, state } : null;
}

type Chats = { questions: number; conversations: number; answered: number; to_a_person: number; not_known: number; emergencies: number };
export type WorkReport = {
  organisation: string; every: "week" | "month"; first_day: string; last_day: string; period: string; chats: Chats; before: Chats | null;
  topics: { label: string; questions: number }[]; notes: string[]; sample: boolean;
  work: { refills_asked: number; refills_waiting_now: number; patients_with_access: number; documents_approved: number };
};
export type WorkReports = {
  reports: { report_id: string; every: "week" | "month"; first_day: string; last_day: string }[]; email_ready: boolean;
  schedules: { id: string; every: "week" | "month"; who: "me" | "managers"; ran_at: number | null }[];
};
export type MyQuestion = { id: string; every: "day" | "week"; question: string; answer: string; ran_at: number | null };

/** A plain day of a report. It has no time zone, so it must not move with the reader's clock. */
export const dayText = (iso: string): string => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

/** The difference from the period before, in words. It does not say if more is good or bad. */
export function change(now: number, before: number | undefined, every: string): string {
  if (before === undefined) return `no numbers for the ${every} before`;
  if (now === before) return `same as the ${every} before`;
  return `${Math.abs(now - before)} ${now > before ? "more" : "fewer"} than the ${every} before`;
}

export type Widget = { key: string; origins: string[]; enabled: boolean; daily_limit: number; used_today: number };
/** The line that a client puts on its website. */
export const widgetCode = (address: string, key: string): string => `<script src="${address}/widget.js" data-key="${key}" async></script>`;
/** One website on each line. Spaces and empty lines do not matter. */
export const originList = (text: string): string[] => text.split(/[\s,]+/).filter(Boolean);

export type Webhook = { hook_id: string; url: string; created_at: number; last: { status: "waiting" | "sent" | "failed"; detail: string; tries: number; kind: string; at: number } | null };
const EVENT: Record<string, string> = { "care_request.created": "care request", "refill.requested": "refill request", "work_report.ready": "work report" };
export function webhookText({ last }: Webhook): string {
  if (!last) return "No message yet.";
  const about = `${EVENT[last.kind] ?? last.kind}, ${when(last.at)}`;
  if (last.status === "sent") return `Last message arrived: ${about}.`;
  if (last.status === "failed") return `Last message was given up: ${about}. ${last.detail}`;
  return last.tries ? `Trying again: ${about}. ${last.detail}` : `Waiting to send: ${about}.`;
}
export type AlertLevel = "off" | "urgent" | "all";
