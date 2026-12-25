"use client";
import { useEffect, useRef, useState } from "react";
import { postJSON, WORKSPACE } from "@/lib/api";
import { readAppReturn, said } from "@/lib/workspace";
import s from "./workspace.module.css";

/** Slack or Google sends the person back here. The code works once, and leaves the address bar at once. */
export function Connected() {
  const [text, setText] = useState("Finishing the sign-in…");
  const [bad, setBad] = useState(false);
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const back = readAppReturn(window.location.search);
    window.history.replaceState(null, "", window.location.pathname);
    if (!back) {
      setBad(true);
      setText("The sign-in was stopped. Nothing was connected.");
      return;
    }
    postJSON<{ name: string }>("v1/org/apps/finish", back, WORKSPACE)
      .then(({ name }) => setText(`You are signed in to ${name}.`))
      .catch((e) => { setBad(true); setText(said(e)); });
  }, []);
  return (
    <main className={s.door}><div>
      <h1>Connect an app</h1>
      <p className={bad ? s.bad : undefined} role={bad ? "alert" : "status"}>{text}</p>
      <p><a href="/workspace?view=apps">Go to your apps</a></p>
    </div></main>
  );
}
