import type { Metadata } from "next";
import Link from "next/link";
import { Stop } from "@/components/ui/Stop";

export const metadata: Metadata = { title: "Page not found · Sahay" };

export default function NotFound() {
  return (
    <Stop title="This page does not exist" text="The link can be old, or the address can have a mistake.">
      <Link className="btn primary" href="/">Go to the start page</Link>
      <Link className="btn" href="/demo">Open the live demo</Link>
    </Stop>
  );
}
