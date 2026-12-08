"use client";

import { useEffect, useState } from "react";
import Clover from "./Clover";
import s from "./landing.module.css";

const KEY = "sahay:intro-seen";

/**
 * First-load intro: brown card with the mark, then it lifts away to reveal the page.
 * The whole sequence runs in CSS (so it still clears if scripts fail) and is hidden
 * outright under prefers-reduced-motion. Script only adds skip + once-per-session.
 */
export default function Intro() {
  const [gone, setGone] = useState(false);

  useEffect(() => {
    let seen = false;
    try {
      seen = sessionStorage.getItem(KEY) === "1";
      sessionStorage.setItem(KEY, "1");
    } catch {
      /* storage blocked: just play it */
    }
    if (seen) {
      setGone(true);
      return;
    }
    const skip = () => setGone(true);
    window.addEventListener("keydown", skip, { once: true });
    window.addEventListener("wheel", skip, { once: true, passive: true });
    window.addEventListener("touchstart", skip, { once: true, passive: true });
    return () => {
      window.removeEventListener("keydown", skip);
      window.removeEventListener("wheel", skip);
      window.removeEventListener("touchstart", skip);
    };
  }, []);

  if (gone) return null;

  return (
    <div
      className={s.intro}
      onAnimationEnd={(e) => {
        if (e.target === e.currentTarget) setGone(true);
      }}
    >
      <div className={s.introCard}>
        <Clover size={84} className={s.introMark} />
      </div>
      <button type="button" className={s.introSkip} onClick={() => setGone(true)}>
        Skip intro
      </button>
    </div>
  );
}
