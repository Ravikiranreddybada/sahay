"use client";
import Link from "next/link";

export const TRY_EVENT = "sahay:try";

/** Opens the assistant panel on this page. Without JavaScript it is a link to the live demo. */
export function TryButton({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <Link href="/demo" className={className} onClick={(e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      // The live demo already shows the assistant, so the link does its normal work there.
      const taken = !window.dispatchEvent(new CustomEvent(TRY_EVENT, { cancelable: true, detail: e.currentTarget }));
      if (taken) e.preventDefault();
    }}>{children}</Link>
  );
}
