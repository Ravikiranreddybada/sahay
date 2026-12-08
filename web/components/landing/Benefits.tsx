"use client";

import { useState } from "react";
import Clover, { Arrow } from "./Clover";
import s from "./landing.module.css";

type Msg = { from: "you" | "sahay"; text: string };
type Slide = { topic: string; title: [string, string, string]; chat: Msg[] };

const SLIDES: Slide[] = [
  {
    topic: "Refills",
    title: ["Refills that", "arrive before", "they run out"],
    chat: [
      { from: "you", text: "Papa's BP tablets are almost over. Can you reorder them?" },
      {
        from: "sahay",
        text: "Telmisartan 40 mg, 30 tablets, from the same pharmacy as last month. I'll place the order only after you say yes.",
      },
      { from: "you", text: "Yes, go ahead." },
      { from: "sahay", text: "Ordered. It should arrive Thursday. I'll check in again in 25 days, before the strip runs low." },
    ],
  },
  {
    topic: "Insurance",
    title: ["Insurance claims", "without the", "paper chase"],
    chat: [
      { from: "you", text: "Amma's hospital bill came to ₹48,200. How do we claim it?" },
      {
        from: "sahay",
        text: "Her policy covers planned hospital stays. You'll need the discharge summary, the final bill and pharmacy receipts. Shall I make a checklist?",
      },
      { from: "you", text: "Please. The receipts are somewhere in a folder." },
      { from: "sahay", text: "Checklist ready. Three of five are already in her documents. Nothing goes to the insurer until you review it." },
    ],
  },
  {
    topic: "Urgent signs",
    title: ["Urgent signs", "get a straight", "answer"],
    chat: [
      { from: "you", text: "Dadi has chest pain and she's sweating a lot." },
      {
        from: "sahay",
        text: "This could be an emergency. Call 112 now or go to the nearest hospital. Please don't wait for an appointment.",
      },
      { from: "you", text: "Calling now." },
      { from: "sahay", text: "Here is her medicine list and allergies, ready to show the doctors when you arrive." },
    ],
  },
  {
    topic: "Sharing",
    title: ["Shared care,", "with consent", "from each person"],
    chat: [
      { from: "you", text: "Can my brother see Papa's lab reports too?" },
      {
        from: "sahay",
        text: "I can share Papa's lab reports with Rohan, view-only, for 30 days. Papa needs to approve it first. Shall I ask him?",
      },
      { from: "you", text: "Yes, ask him." },
      { from: "sahay", text: "Request sent to Papa. Nothing is shared until he says yes." },
    ],
  },
];

const pad = (n: number) => String(n).padStart(2, "0");

export default function Benefits() {
  const [i, setI] = useState(0);
  const slide = SLIDES[i];
  const go = (d: number) => setI((v) => (v + d + SLIDES.length) % SLIDES.length);

  return (
    <section id="assistant" className={`${s.panel} ${s.olivePanel} ${s.rise}`} data-reveal aria-labelledby="benefits-title">
      <div className={s.benefitsCopy}>
        <p className={s.counter} aria-live="polite">
          <span className={s.srOnly}>Example </span>
          {pad(i + 1)}/{pad(SLIDES.length)}
          <span className={s.srOnly}>: {slide.topic}</span>
        </p>
        <h2 id="benefits-title" className={s.benefitsTitle} key={i}>
          {slide.title.map((line) => (
            <span key={line} className={s.line}>
              {line}
            </span>
          ))}
        </h2>
        <div className={s.arrows}>
          <button type="button" className={s.roundBtn} onClick={() => go(-1)} aria-label="Previous example">
            <Arrow className={s.flip} />
          </button>
          <button type="button" className={s.roundBtn} onClick={() => go(1)} aria-label="Next example">
            <Arrow />
          </button>
        </div>
      </div>

      <div className={s.chatCard}>
        <p className={s.chatHead}>
          Example conversation. <strong>{slide.topic}</strong>
        </p>
        <ol className={s.chat} key={i}>
          {slide.chat.map((m, k) => (
            <li
              key={k}
              className={m.from === "you" ? s.bubbleYou : s.bubbleSahay}
              style={{ animationDelay: `${k * 90}ms` }}
            >
              <span className={s.srOnly}>{m.from === "you" ? "You: " : "Sahay: "}</span>
              <span className={m.from === "you" ? s.avatarOlive : s.avatarOrange} aria-hidden="true">
                <Clover size={20} />
              </span>
              <span className={s.bubbleText}>{m.text}</span>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
