"use client";

import { useRef, useState } from "react";
import { Arrow } from "./Clover";
import s from "./landing.module.css";

type Choice = "yes" | "no" | "little";
type Answers = { ease: number | null; refills: Choice | null; papers: Choice | null; meds: Choice | null };

const EMPTY: Answers = { ease: null, refills: null, papers: null, meds: null };
const SAMPLE = 70;

/** Care readiness, 0–100. A checklist score about organisation, not health. */
function score(a: Answers): number {
  const ease = a.ease ? a.ease * 4 : 0; // up to 40
  const yn = (c: Choice | null) => (c === "yes" ? 20 : c === "little" ? 10 : 0);
  return Math.round(ease + yn(a.refills) + yn(a.papers) + yn(a.meds));
}

function band(n: number) {
  if (n >= 75)
    return {
      label: "Well prepared",
      text: "Your family's care is well organised. Sahay can help you organise medicines and lab results in a shared record.",
    };
  if (n >= 40)
    return {
      label: "Average",
      text: "The basics are in place. Keep medicine lists and lab reports together so they are ready for the next visit.",
    };
  return {
    label: "Getting started",
    text: "A lot of it lives in people's heads right now. Sahay can help you put it in one place, one step at a time.",
  };
}

function YesNo({
  name,
  value,
  onChange,
  withLittle,
}: {
  name: string;
  value: Choice | null;
  onChange: (c: Choice) => void;
  withLittle?: boolean;
}) {
  const opts: [Choice, string][] = withLittle
    ? [["yes", "Yes"], ["no", "No"], ["little", "A little"]]
    : [["yes", "Yes"], ["no", "No"]];
  return (
    <div className={s.choices} role="radiogroup" aria-labelledby={`${name}-q`} data-count={opts.length}>
      {opts.map(([v, label]) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={value === v}
          className={s.choice}
          onClick={() => onChange(v)}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export default function CareCheck() {
  const [a, setA] = useState<Answers>(EMPTY);
  const [result, setResult] = useState<number | null>(null);
  const [missing, setMissing] = useState(false);
  const scoreRef = useRef<HTMLElement>(null);
  const set = <K extends keyof Answers>(k: K, v: Answers[K]) => {
    setA((p) => ({ ...p, [k]: v }));
    setMissing(false);
  };

  const complete = a.ease !== null && a.refills !== null && a.papers !== null && a.meds !== null;
  const submit = () => {
    if (!complete) {
      setMissing(true);
      return;
    }
    setResult(score(a));
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    requestAnimationFrame(() => {
      scoreRef.current?.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
      scoreRef.current?.focus({ preventScroll: true });
    });
  };

  const shown = result ?? SAMPLE;
  const b = band(shown);
  const answered = [a.ease, a.refills, a.papers, a.meds].filter((x) => x !== null).length;

  return (
    <>
      <section id="checkup" className={`${s.panel} ${s.greyPanel} ${s.rise}`} data-reveal aria-labelledby="check-title">
        <h2 id="check-title" className={s.checkTitle}>
          Family care
          <br />
          check-up
        </h2>
        <p className={s.checkLede}>
          Four quick questions about how organised your family&apos;s care is. This checks readiness, not health.
        </p>

        <form
          className={s.questions}
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <fieldset className={s.qCard}>
            <legend className={s.qHead} id="ease-q">
              <span className={s.qNum} aria-hidden="true">01</span>
              <span>On a scale of 1–10, how easy is it to book a doctor for a parent today?</span>
            </legend>
            <div className={s.scale} role="radiogroup" aria-labelledby="ease-q">
              {Array.from({ length: 10 }, (_, k) => k + 1).map((n) => (
                <button
                  key={n}
                  type="button"
                  role="radio"
                  aria-checked={a.ease === n}
                  className={s.scaleBtn}
                  onClick={() => set("ease", n)}
                >
                  {n}
                </button>
              ))}
            </div>
          </fieldset>

          <fieldset className={s.qCard}>
            <legend className={s.qHead} id="refills-q">
              <span className={s.qNum} aria-hidden="true">02</span>
              <span>Do you know when each family member&apos;s next medicine refill is due?</span>
            </legend>
            <YesNo name="refills" value={a.refills} onChange={(v) => set("refills", v)} />
          </fieldset>

          <fieldset className={s.qCard}>
            <legend className={s.qHead} id="papers-q">
              <span className={s.qNum} aria-hidden="true">03</span>
              <span>Are everyone&apos;s insurance policies and documents kept in one place?</span>
            </legend>
            <YesNo name="papers" value={a.papers} onChange={(v) => set("papers", v)} />
          </fieldset>

          <fieldset className={s.qCard}>
            <legend className={s.qHead} id="meds-q">
              <span className={s.qNum} aria-hidden="true">04</span>
              <span>Does more than one person know which medicines each elder takes?</span>
            </legend>
            <YesNo name="meds" value={a.meds} onChange={(v) => set("meds", v)} withLittle />
          </fieldset>

          <div className={s.submitRow}>
            <button type="submit" className={s.submit}>
              <span>See my score</span>
              <span className={s.submitDot} aria-hidden="true">
                <Arrow />
              </span>
            </button>
            <p className={s.submitNote} role="status">
              {missing ? `Answer all four to see your score. ${answered} of 4 done.` : ""}
            </p>
          </div>
        </form>
      </section>

      <section
        id="score"
        ref={scoreRef}
        tabIndex={-1}
        className={`${s.scoreSection} ${s.rise}`}
        data-reveal
        aria-labelledby="score-title"
      >
        <div className={s.scoreCopy}>
          <h2 id="score-title" className={s.scoreTitle}>
            Your family&apos;s
            <br />
            care score
          </h2>
          <p className={s.finalRow}>
            <span className={s.finalLabel}>{result === null ? "Sample score:" : "Final score:"}</span>
            <span className={s.chip}>
              {shown} ({b.label})
            </span>
          </p>
          <p className={s.scoreText} aria-live="polite">
            {result === null
              ? "This is what a result looks like. Answer the four questions above to see your own family's score."
              : b.text}
          </p>
          {result !== null && (
            <a href="/app" className={`${s.pill} ${s.pillOutline} ${s.scoreCta}`}>
              Start with Sahay <Arrow className={s.pillIcon} />
            </a>
          )}
        </div>

        <div className={s.bigWrap}>
          <span className={`${s.rings} ${s.ringsTop}`} aria-hidden="true" />
          <span className={s.big} data-digits={String(shown).length} key={shown} aria-hidden="true">
            {shown}
          </span>
          <span className={`${s.rings} ${s.ringsBottom}`} aria-hidden="true" />
          <a href="#checkup" className={s.upBadge} aria-label="Back to the check-up">
            <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true" focusable="false">
              <path d="M9.5 15.5 15 10.5l5.5 5M9.5 20.5 15 15.5l5.5 5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </a>
        </div>
      </section>
    </>
  );
}
