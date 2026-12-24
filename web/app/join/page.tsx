import type { Metadata } from "next";
import { Join } from "@/components/workspace/Join";

export const metadata: Metadata = { title: "Join · Sahay", referrer: "no-referrer", robots: { index: false } };

export default function Page() {
  return <Join />;
}
