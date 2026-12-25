"use client";
import { useState } from "react";
import { devSignIn, devStaffSignIn, leaveWorkspace, showcase, workspaceAvailable } from "@/lib/api";
import { Field, Say } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

/** The people that backend/loadtest/showcase_seed.py makes. */
const CAST = [["Owner", "owner@city.test"], ["Nurse", "nurse@city.test"], ["Patient", "suresh@home.test"]] as const;

/** The identity provider signs people in. On a developer's computer an e-mail address stands in for it. */
export function SignIn({ next, onDone }: { next: string; onDone: () => void }) {
  const [email, setEmail] = useState("");
  const action = useAction();
  if (!workspaceAvailable) return <><p>This is the public demo. It has no client workspaces.</p><p><a className={c.primary} href="/console">Open the demo console</a></p></>;
  if (!devSignIn) return <><p>Sign in with the e-mail address that was invited.</p><p><a className={c.primary} href={`/auth/login?next=${encodeURIComponent(next)}`}>Sign in</a></p></>;
  const enter = async (address: string) => { if (await action.run(() => devStaffSignIn(address), "Signed in.")) onDone(); };
  return (
    <form className={s.form} onSubmit={(e) => { e.preventDefault(); void enter(email); }}>
      {showcase && next.startsWith("/workspace") && <div className={s.row}>{CAST.map(([who, address]) => <button key={who} type="button" className={c.primary} disabled={action.busy} onClick={() => void enter(address)}>{who}</button>)}</div>}
      <p className={c.sample}>Developer sign-in. It checks nothing and works only on this computer.</p>
      <Field label="E-mail" type="email" autoComplete="email" value={email} required onChange={(e) => setEmail(e.target.value)} />
      <Say message={action.message} />
      <button type="submit" className={c.primary} aria-busy={action.busy} disabled={action.busy}>Sign in</button>
    </form>
  );
}

export function Leave() {
  const action = useAction();
  return (
    <div className={s.leave}>
      <button type="button" className={c.quiet} disabled={action.busy} onClick={() => void action.run(async () => window.location.assign(await leaveWorkspace()), "Signed out.")}>Sign out</button>
      <Say message={action.message} />
    </div>
  );
}
