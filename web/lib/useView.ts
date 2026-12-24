"use client";
import { useEffect, useState } from "react";
import { readParam, writeParam } from "./urlState";

const KEY = "view";

/** The open view of a console, kept in the address. Refresh, Back and a shared link open the same view. */
export function useView<V extends string>(allowed: readonly V[], start: string | undefined, fallback: V): [V, (next: V) => void] {
  const pick = (wanted: string | null | undefined): V => allowed.find((v) => v === wanted) ?? fallback;
  const [view, setView] = useState<V>(pick(start));
  useEffect(() => {
    const onBack = () => setView(pick(readParam(KEY)));
    window.addEventListener("popstate", onBack);
    return () => window.removeEventListener("popstate", onBack);
  });
  return [view, (next) => { setView(next); writeParam(KEY, next); }];
}
