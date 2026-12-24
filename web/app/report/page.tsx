import type { Metadata } from "next";
import { OpenReport } from "@/components/workspace/OpenReport";

export const metadata: Metadata = { title: "Your report · Sahay", referrer: "no-referrer", robots: { index: false } };

export default function Page() {
  return <OpenReport />;
}
