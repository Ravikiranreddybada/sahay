"use client";
import { useCallback, useEffect, useState } from "react";
import { getJSON } from "@/lib/api";

/** Reads one address and reads it again when it changes. An old answer never replaces a newer one. */
export function useLoad<T>(path: string, as: string) {
  const [state, setState] = useState<{ data: T | null; error: string | null; busy: boolean }>({ data: null, error: null, busy: true });
  const [round, setRound] = useState(0);
  useEffect(() => {
    let left = false;
    setState((s) => ({ ...s, error: null, busy: true }));
    getJSON<T>(path, as)
      .then((data) => { if (!left) setState({ data, error: null, busy: false }); })
      .catch((e) => { if (!left) setState((s) => ({ ...s, error: e instanceof Error ? e.message : String(e), busy: false })); });
    return () => { left = true; };
  }, [path, as, round]);
  return { ...state, reload: useCallback(() => setRound((n) => n + 1), []) };
}
