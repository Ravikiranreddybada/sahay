"use client";
import Link from "next/link";

export const TRY_EVENT = "sahay:try";
export type TryRequest = { opener: HTMLElement; question?: string };

export const LAUNCHER_ID = "ask-sahay";

/** A press that came while the page was loading, before the panel could hear it. */
let early: TryRequest | null = null;
export function takeEarly(): TryRequest | null {
  const request = early;
  early = null;
  return request;
}

/** Opens the assistant panel, with a question when there is one. False when this page has no panel. */
export function askSahay(opener: HTMLElement, question?: string): boolean {
  const detail = { opener, question };
  if (!window.dispatchEvent(new CustomEvent<TryRequest>(TRY_EVENT, { cancelable: true, detail }))) return true;
  // Nobody listens, but the launcher is on the page: the panel is still starting, and takes the request when it is ready.
  if (!document.getElementById(LAUNCHER_ID)) return false;
  early = detail;
  return true;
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
