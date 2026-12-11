import type { Metadata } from "next";
import { SharedBrief } from "@/components/SharedBrief";

export const metadata: Metadata = { title: "Visit brief · Sahay", robots: { index: false } };

export default function Page() {
  return <SharedBrief />;
}
