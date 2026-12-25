"use client";
import { useEffect, useState } from "react";
import { postJSON, SignInNeededError, WORKSPACE } from "@/lib/api";
import { readJoinToken, said } from "@/lib/workspace";
import { Leave, SignIn } from "./SignIn";
import s from "./workspace.module.css";
import c from "@/components/console/console.module.css";

const KEPT = "sahay.join"; // the sign-in leaves this page and comes back, and the part after "#" would be lost
type State = { at: "reading" | "none" | "ready" | "signin" | "busy" } | { at: "failed"; text: string };

/** Opens an invitation. The link proves the invitation; the sign-in proves the e-mail address. */
export function Join() {
  const [token, setToken] = useState<string | null>(null);
  const [state, setState] = useState<State>({ at: "reading" });
  useEffect(() => {
    const given = readJoinToken(window.location.hash);
    if (given) {
      window.sessionStorage.setItem(KEPT, given);
      window.history.replaceState(null, "", "/join"); // out of the address bar and the browser history
    }
    const found = given ?? window.sessionStorage.getItem(KEPT);
    setToken(found);
    setState({ at: found ? "ready" : "none" });
  }, []);

  async function join() {
    setState({ at: "busy" });
    try {
      await postJSON("v1/join", { token }, WORKSPACE);
      window.sessionStorage.removeItem(KEPT);
      window.location.assign("/workspace");
    } catch (e) {
      setState(e instanceof SignInNeededError ? { at: "signin" } : { at: "failed", text: said(e) });
    }
  }
  return (
    <main className={s.door}>
      <div>
        <h1>Join your organisation</h1>
        {state.at === "reading" && <p role="status">Reading the invitation…</p>}
        {state.at === "none" && <p>This page needs an invitation link. Open the link that your organisation sent you.</p>}
        {(state.at === "ready" || state.at === "busy") && (
          <><p>You were invited to use Sahay with your organisation. Sign in with the e-mail address that got the invitation.</p>
            <p><button type="button" className={c.primary} aria-busy={state.at === "busy"} disabled={state.at === "busy"} onClick={() => void join()}>{state.at === "busy" ? "Joining…" : "Accept the invitation"}</button></p></>
        )}
        {state.at === "signin" && <SignIn next="/join" onDone={() => void join()} />}
        {state.at === "failed" && (
          <><p className={s.bad} role="alert">{state.text}</p>
            <p><button type="button" className={c.primary} onClick={() => void join()}>Try again</button></p>
            <p>Did you sign in with another address? Sign out, then open the link again.</p><Leave /></>
        )}
      </div>
    </main>
  );
}
