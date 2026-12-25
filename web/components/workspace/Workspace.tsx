"use client";
import { useEffect, useState } from "react";
import { Assistant } from "@/components/assistant/Assistant";
import { getJSON, SignInNeededError, WORKSPACE } from "@/lib/api";
import type { Org } from "@/lib/orgs";
import { said, viewsFor } from "@/lib/workspace";
import { Leave, SignIn } from "./SignIn";
import { WorkspaceConsole } from "./WorkspaceConsole";
import s from "./workspace.module.css";

type State = { at: "loading" | "signin" } | { at: "failed"; text: string } | { at: "in"; org: Org };

/** One address for everybody of a live client. The API says who the person is; the page follows. */
export function Workspace({ view, failed }: { view?: string; failed: boolean }) {
  const [state, setState] = useState<State>({ at: "loading" });
  const [round, setRound] = useState(0);
  useEffect(() => {
    let left = false;
    getJSON<Org>("v1/org", WORKSPACE).then((org) => { if (!left) setState({ at: "in", org }); })
      .catch((e) => { if (!left) setState(e instanceof SignInNeededError ? { at: "signin" } : { at: "failed", text: said(e) }); });
    return () => { left = true; };
  }, [round]);

  if (state.at === "in" && viewsFor(state.org.role).length) return <WorkspaceConsole start={state.org} view={view} />;
  if (state.at === "in" && state.org.role === "patient") {
    return <main className={s.patient}><h1 className="sr-only">{state.org.name}</h1><Assistant org={state.org} /><Leave /></main>;
  }
  return (
    <main className={s.door}>
      <div>
        <h1>Your organisation&apos;s workspace</h1>
        {failed && <p className={s.bad} role="alert">The sign-in did not finish. Please try again.</p>}
        {state.at === "loading" && <p role="status">Opening the workspace…</p>}
        {state.at === "signin" && <SignIn next="/workspace" onDone={() => { setState({ at: "loading" }); setRound((n) => n + 1); }} />}
        {(state.at === "failed" || state.at === "in") && (
          <><p className={s.bad} role="alert">{state.at === "failed" ? state.text : "Your account has no page here."}</p>
            <p>If you have an invitation link, open it first. Without one, ask an owner of your organisation.</p><Leave /></>
        )}
      </div>
    </main>
  );
}
