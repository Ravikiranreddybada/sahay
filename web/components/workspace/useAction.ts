"use client";
import { useState } from "react";
import { ReauthRequiredError, SignInNeededError } from "@/lib/api";
import { said } from "@/lib/workspace";

export type Message = { bad: boolean; text: string; signIn?: boolean } | null;

/** Runs one change at a time and keeps what to tell the person about it. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<Message>(null);
  async function run(work: () => Promise<unknown>, done: string): Promise<boolean> {
    setBusy(true);
    setMessage(null);
    try {
      await work();
      setMessage({ bad: false, text: done });
      return true;
    } catch (e) {
      setMessage({ bad: true, text: said(e), signIn: e instanceof ReauthRequiredError || e instanceof SignInNeededError });
      return false;
    } finally {
      setBusy(false);
    }
  }
  return { busy, message, run, clear: () => setMessage(null) };
}
