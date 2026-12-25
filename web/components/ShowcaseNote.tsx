import { showcase } from "@/lib/api";

/** Stands on every page of the local showcase, so nobody takes the made-up hospital for a real one. */
export function ShowcaseNote() {
  if (!showcase) return null;
  return <p style={{ margin: 0, padding: "8px 16px", background: "#fbf1dc", color: "#5f3a00", fontWeight: 600, fontSize: 14 }}>Showcase: made-up hospital, people and services. Nothing leaves this computer.</p>;
}
