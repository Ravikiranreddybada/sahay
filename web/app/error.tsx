"use client";
import { Stop } from "@/components/ui/Stop";

export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <Stop title="This page stopped" text="Something went wrong while it was open. Try again, or go back to the start page.">
      <button type="button" className="btn primary" onClick={() => retry()}>Try again</button>
      <a className="btn" href="/">Go to the start page</a>
    </Stop>
  );
}
