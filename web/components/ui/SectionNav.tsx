"use client";
import { useEffect, useState } from "react";
import { Pill } from "./Motion";

/** Links to the parts of a long page. It stays in view, and it marks the part that is on the screen. */
export function SectionNav({ items, label }: { items: [id: string, name: string][]; label: string }) {
  const [now, setNow] = useState<string | undefined>(items[0]?.[0]);
  const ids = items.map(([id]) => id).join();
  useEffect(() => {
    const parts = ids.split(",").map((id) => document.getElementById(id)).filter((el) => el !== null);
    const page = parts[0]?.closest(".page");
    if (!page) return;
    const mark = () => {
      const line = page.getBoundingClientRect().top + 150;
      const atEnd = page.scrollTop + page.clientHeight >= page.scrollHeight - 4;
      const byPlace = [...parts].sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
      const above = byPlace.filter((el) => el.getBoundingClientRect().top <= line);
      setNow((atEnd ? byPlace.at(-1) : above.at(-1) ?? byPlace[0])?.id);
    };
    mark();
    page.addEventListener("scroll", mark, { passive: true });
    return () => page.removeEventListener("scroll", mark);
  }, [ids]);
  return (
    <nav className="section-nav" aria-label={label}>
      <ul>{items.map(([id, name]) => (
        <li key={id}><a href={`#${id}`} aria-current={now === id ? "location" : undefined}>{now === id && <Pill id="section" />}{name}</a></li>
      ))}</ul>
    </nav>
  );
}
