"use client";

import { useEffect } from "react";

/**
 * Scroll choreography for the landing page, no libraries:
 * - marks the root as script-enabled so reveal styles only hide content when they can show it again
 * - IntersectionObserver sets data-in on [data-reveal] elements
 * - writes --hero-p (0..1) on the root for the sphere drift
 * It also paints the page behind the landing so overscroll never shows the app's dark body.
 */
export default function Effects({ rootId }: { rootId: string }) {
  useEffect(() => {
    const root = document.getElementById(rootId);
    if (!root) return;
    root.dataset.js = "1";

    const prevBg = document.body.style.background;
    document.body.style.background = "#E7DCD8";

    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            (e.target as HTMLElement).dataset.in = "1";
            io.unobserve(e.target);
          }
        }
      },
      { rootMargin: "0px 0px -12% 0px", threshold: 0.08 },
    );
    root.querySelectorAll<HTMLElement>("[data-reveal]").forEach((el) => io.observe(el));

    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
    let raf = 0;
    const update = () => {
      raf = 0;
      const h = window.innerHeight || 1;
      const p = Math.min(1, Math.max(0, window.scrollY / h));
      root.style.setProperty("--hero-p", reduce.matches ? "0" : p.toFixed(4));
    };
    const onScroll = () => {
      if (!raf) raf = requestAnimationFrame(update);
    };
    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);

    return () => {
      io.disconnect();
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (raf) cancelAnimationFrame(raf);
      document.body.style.background = prevBg;
      delete root.dataset.js;
    };
  }, [rootId]);

  return null;
}
