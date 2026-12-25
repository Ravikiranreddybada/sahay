"use client";
import { useState } from "react";
import { Check, Copy } from "../Icons";

/** Copies a text and says what happened. */
export function CopyButton({ text, label, className = "btn" }: { text: string; label: string; className?: string }) {
  const [state, setState] = useState<"idle" | "done" | "failed">("idle");
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("done");
    } catch {
      setState("failed");
    }
    window.setTimeout(() => setState("idle"), 2400);
  }
  return (
    <button type="button" className={className} onClick={copy}>
      {state === "done" ? <Check size={16} /> : <Copy size={16} />}
      <span aria-live="polite">{state === "done" ? "Copied" : state === "failed" ? "Select it and copy" : label}</span>
    </button>
  );
}
