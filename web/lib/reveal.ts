import { useCallback, useEffect, useState } from "react";

const TICK_MS = 30;
const MAX_TICKS = 30; // a long answer is whole in about a second

const wordsOf = (text: string): string[] => text.match(/\S+\s*/g) ?? [];
export const firstWords = (text: string, count: number): string => {
  const words = wordsOf(text);
  return count >= words.length ? text : words.slice(0, count).join("");
};

/** Shows a checked answer word by word. The words are already final: only the way they appear changes. */
export function useReveal() {
  const [state, setState] = useState<{ text: string; shown: number; total: number; step: number } | null>(null);
  const typing = !!state && state.shown < state.total;

  useEffect(() => {
    if (!typing) return;
    const timer = setInterval(() => setState((now) => now && { ...now, shown: now.shown + now.step }), TICK_MS);
    return () => clearInterval(timer);
  }, [typing]);

  /** `whole` is for text that must not wait, such as an emergency. */
  const start = useCallback((text: string, whole: boolean) => {
    const total = wordsOf(text).length;
    const step = Math.max(1, Math.ceil(total / MAX_TICKS));
    const still = whole || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    setState({ text, total, step, shown: still ? total : step });
  }, []);
  const clear = useCallback(() => setState(null), []);
  /** The part of this answer to show now. Another answer, such as a later error, is shown whole. */
  const view = (answer: string) => (state?.text === answer ? firstWords(answer, state.shown) : answer);

  /** How much of this answer to show now, from 0 to 1. */
  const part = (answer: string) => (state?.text === answer && state.total ? Math.min(1, state.shown / state.total) : 1);

  return { start, clear, view, part, text: state?.text ?? "", draft: state ? firstWords(state.text, state.shown) : "", typing };
}
