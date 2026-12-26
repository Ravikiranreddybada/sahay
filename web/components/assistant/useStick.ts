import { useCallback, useEffect, useRef, useState } from "react";

const NEAR_PX = 80;
const ABOVE_PX = 20;

/** Where the log rests: at its end, but never past the last question. A long answer is read from its start. */
function restOf(box: HTMLElement): number {
  const end = box.scrollHeight - box.clientHeight;
  const asked = [...box.querySelectorAll<HTMLElement>("[data-asked]")].at(-1);
  return asked ? Math.min(end, asked.offsetTop - ABOVE_PX) : end;
}

/** Follows new messages while the reader is with them. A reader who scrolled up to read is left alone. */
export function useStick(change: string) {
  const log = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const [away, setAway] = useState(false);

  const look = useCallback(() => {
    const box = log.current;
    if (!box) return;
    following.current = box.scrollTop >= restOf(box) - NEAR_PX;
    setAway(box.scrollHeight - box.scrollTop - box.clientHeight > NEAR_PX);
  }, []);
  /** The log only, never the page around it. */
  const toEnd = useCallback(() => log.current?.scrollTo({ top: log.current.scrollHeight }), []);
  /** After a new question: follow it, wherever the reader was. */
  const follow = useCallback(() => { following.current = true; }, []);

  useEffect(() => {
    const box = log.current;
    if (box && following.current) box.scrollTo({ top: Math.max(box.scrollTop, restOf(box)) });
    look();
  }, [change, look]);

  return { log, away, look, toEnd, follow };
}
