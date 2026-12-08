import { getAccount } from "./account";

/** Demo members (synthetic). The backend signs a session per persona through /v1/auth/dev-login. */
export const PERSONAS = [
  { id: "U1001", name: "Ananya Rao", place: "Bangalore", note: "Parent of Aarav · cares for father Venkat" },
  { id: "U1002", name: "Rahul Mehta", place: "Mumbai", note: "Cataract surgery journey · own records only" },
  { id: "U1003", name: "Fatima Shaikh", place: "Hyderabad", note: "Parent of Zoya · mother's consent expired" },
] as const;

export type Profile = { id: string; name: string; place: string; note: string; seeded: boolean };

/** Who a member id is: a seeded demo family, or an account made on /signup (no records yet). */
export function persona(id: string): Profile {
  const p = PERSONAS.find((x) => x.id === id);
  if (p) return { ...p, seeded: true };
  const a = getAccount();
  if (a && a.sub === id) return { id, name: a.name, place: a.city, note: "", seeded: false };
  return { id, name: "Member", place: "", note: "", seeded: false };
}

export const initials = (name: string) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join("") || "?";
