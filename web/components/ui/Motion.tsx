"use client";
import { LazyMotion, MotionConfig, domMax } from "motion/react";
import * as m from "motion/react-m";
import { AnimatePresence } from "motion/react";

const SPRING = { type: "spring", stiffness: 420, damping: 36, mass: 0.8 } as const;

/** Motion for the whole product. A person who asked the system for less motion gets fades only. */
export function MotionRoot({ children }: { children: React.ReactNode }) {
  return <LazyMotion features={domMax} strict><MotionConfig reducedMotion="user" transition={SPRING}>{children}</MotionConfig></LazyMotion>;
}

/** The glass marker behind the chosen tab. It slides between the tabs that share an `id`. */
export function Pill({ id, className = "pill-on" }: { id: string; className?: string }) {
  return <m.span layoutId={id} className={className} aria-hidden />;
}

/** A drill-down that opens and closes with its own height. Closed content is not in the page. */
export function Expand({ open, children, id, className }: { open: boolean; children: React.ReactNode; id?: string; className?: string }) {
  return (
    <AnimatePresence initial={false}>
      {open && (
        <m.div id={id} initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.24, ease: [0.2, 0.75, 0.2, 1] }} style={{ overflow: "hidden" }}>
          <div className={className}>{children}</div>
        </m.div>
      )}
    </AnimatePresence>
  );
}
