"use client";
import Link from "next/link";

export const TRY_EVENT = "sahay:try";
export type TryRequest = { opener: HTMLElement; question?: string };

/** Opens the assistant panel, with a question when there is one. False when this page has no panel. */
export function askSahay(opener: HTMLElement, question?: string): boolean {
  return !window.dispatchEvent(new CustomEvent<TryRequest>(TRY_EVENT, { cancelable: true, detail: { opener, question } }));
}

/** Opens the assistant panel on this page. Without JavaScript it is a link to the live demo. */
export function TryButton({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <Link href="/demo" className={className} onClick={(e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey) return;
      // The live demo already shows the assistant, so the link does its normal work there.
      if (askSahay(e.currentTarget)) e.preventDefault();
    }}>{children}</Link>
  );
}
