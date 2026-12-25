import type { Metadata } from "next";
import { Connected } from "@/components/workspace/Connected";

export const metadata: Metadata = { title: "Connect an app · Sahay", referrer: "no-referrer", robots: { index: false } };

export default function Page() {
  return <Connected />;
}
