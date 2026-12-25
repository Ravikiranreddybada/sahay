"use client";
import { useState } from "react";
import { delJSON, postJSON, WORKSPACE } from "@/lib/api";
import { when, type MyQuestion } from "@/lib/workspace";
import { useLoad } from "@/components/console/useLoad";
import { Remove, Say } from "./Parts";
import { useAction } from "./useAction";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

const HOME = "v1/org/apps/schedules";

/** Questions that Sahay asks for the person every morning or week. They only read. */
export function MyQuestions({ canAdd }: { canAdd: boolean }) {
  const { data, error, reload } = useLoad<{ schedules: MyQuestion[] }>(HOME, WORKSPACE);
  const [question, setQuestion] = useState("");
  const [every, setEvery] = useState<"day" | "week">("day");
  const action = useAction();
  const add = async () => {
    if (await action.run(() => postJSON(HOME, { question: question.trim(), every }, WORKSPACE), "Saved. The first answer comes after 7 in the morning.")) { setQuestion(""); reload(); }
  };
  if (!canAdd && !data?.schedules.length) return null;
  return (
    <section aria-labelledby="my-questions">
      <h2 id="my-questions" className={c.sub}>Questions that run by themselves</h2>
      <p className={c.muted}>Sahay asks your apps and keeps the last answer here. It only reads. It never sends.</p>
      {error && <p className={c.error} role="alert">{error}</p>}
      <Say message={action.message} />
      {!!data?.schedules.length && <ul className={s.list} aria-label="Your questions">{data.schedules.map((q) => (
        <li key={q.id}><details open={!!q.answer}><summary><b>{q.question}</b><span>{q.every === "day" ? "Every day" : "Every Monday"}. {q.ran_at ? `Last run: ${when(q.ran_at)}` : "Not run yet"}</span></summary>
          <div className={s.body}>{q.answer || "No answer yet."}</div></details>
          <Remove label="Delete" what={q.question} busy={action.busy} onRemove={() => void action.run(() => delJSON(`${HOME}/${q.id}`, WORKSPACE), "The question is deleted.").then((ok) => { if (ok) reload(); })} /></li>))}</ul>}
      {canAdd && <form className={s.form} onSubmit={(e) => { e.preventDefault(); void add(); }}>
        <label className={c.field}>Question<textarea rows={2} minLength={3} maxLength={2000} required value={question} onChange={(e) => setQuestion(e.target.value)} />
          <span>For example: What is in my calendar today, and which messages wait for my answer?</span></label>
        <label className={c.field}>How often<select value={every} onChange={(e) => setEvery(e.target.value as "day" | "week")}><option value="day">Every morning</option><option value="week">Every Monday morning</option></select></label>
        <button type="submit" className={c.primary} disabled={action.busy || question.trim().length < 3}>Save the question</button>
      </form>}
    </section>
  );
}
