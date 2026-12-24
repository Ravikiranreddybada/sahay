"use client";
import { usePathname } from "next/navigation";
import { useEffect } from "react";

/** Shows [data-reveal] sections as they come into view. Content is only hidden while this script can show it. */
export function Reveal({ rootId }: { rootId: string }) {
  const path = usePathname();
  useEffect(() => {
    const root = document.getElementById(rootId);
    if (!root || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const below = Array.from(root.querySelectorAll<HTMLElement>("[data-reveal]"))
      .filter((el) => el.getBoundingClientRect().top > window.innerHeight); // never hide what is already on screen
    const show = new IntersectionObserver((entries) => {
      for (const e of entries) if (e.isIntersecting) {
        (e.target as HTMLElement).dataset.reveal = "in";
        show.unobserve(e.target);
      }
    }, { rootMargin: "0px 0px -8% 0px" });
    below.forEach((el) => { el.dataset.reveal = "wait"; show.observe(el); });
    return () => { show.disconnect(); below.forEach((el) => { el.dataset.reveal = "in"; }); };
  }, [rootId, path]);
  return null;
}
