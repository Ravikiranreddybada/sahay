// What the pages of a live client share. The rules here only shape the screen: the API checks every right again.
import { inOrg, WORKSPACE, type As } from "./api";
import type { Org } from "./orgs";

export { WORKSPACE };

export type View = "setup" | "brand" | "agents" | "documents" | "connections" | "people" | "patients" | "reports" | "requests" | "analytics" | "usage";
const DAILY: View[] = ["setup", "documents", "patients", "reports", "requests", "analytics"];
const ALL: View[] = ["setup", "brand", "agents", "documents", "connections", "people", "patients", "reports", "requests", "analytics", "usage"];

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
  id: string; name: string; what: string; sign_in: "api_key" | "signed_token" | "approval"; state: "ready" | "blocked"; note: string;
  key_optional: boolean; models: string[]; secret_name: string; fields: FormField[];
};
export type Group = { id: string; title: string; what: string; demo: string; options: Option[] };
export type Connection = {
  id: string; kind: string; provider: string; name: string; config: Record<string, string>; last4: string; has_key: boolean; enabled: boolean;
  test_status: "untested" | "passed" | "failed"; test_detail: string; tested_at: number | null; created_at: number;
};
export type Connections = { mode: "demo" | "live"; engine: string; groups: Group[]; connections: Connection[]; can_change: boolean };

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
