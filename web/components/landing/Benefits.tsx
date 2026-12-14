"use client";

import { useState } from "react";
import Clover, { Arrow } from "./Clover";
import s from "./landing.module.css";

type Msg = { from: "you" | "sahay"; text: string };
type Slide = { topic: string; title: [string, string, string]; chat: Msg[] };

const SLIDES: Slide[] = [
  {
    topic: "Medicines",
    title: ["See the", "medicine list", "in one place"],
    chat: [
      { from: "you", text: "What medicines is Papa taking?" },
      { from: "sahay", text: "Here are the current medicines in Papa’s shared record. You can open Health to see their ingredients and the recorded prescribers." },
    ],
  },
  {
    topic: "Lab results",
    title: ["Follow lab", "results over", "time"],
    chat: [
      { from: "you", text: "Is my father’s HbA1c going up?" },
      { from: "sahay", text: "The Health page shows his recorded results in date order, alongside the lab’s reference range." },
    ],
  },
  {
    topic: "Urgent signs",
    title: ["Urgent signs", "get a straight", "answer"],
    chat: [
      { from: "you", text: "Dadi has chest pain and she's sweating a lot." },
      { from: "sahay", text: "This could be an emergency. Call 112 now or go to the nearest emergency room." },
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
          Demo example. <strong>{slide.topic}</strong>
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
