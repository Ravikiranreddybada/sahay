"use client";
import { usePathname } from "next/navigation";
import { showcase } from "@/lib/api";

/** Stands on every page of the local showcase, so nobody takes the made-up hospital for a real one. */
export function ShowcaseNote() {
  const path = usePathname();
  // The website chat fills its small frame, and the page around it says the same.
  if (!showcase || path.startsWith("/widget/")) return null;
  return <p style={{ margin: 0, padding: "8px 16px", background: "#fbf1dc", color: "#5f3a00", fontWeight: 600, fontSize: 14 }}>Showcase: made-up hospital, people and services. Nothing leaves this computer.</p>;
}
