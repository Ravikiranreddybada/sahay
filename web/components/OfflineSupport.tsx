"use client";
import { useEffect } from "react";

/** Registers the worker that shows the emergency numbers when a page cannot load. */
export function OfflineSupport() {
  useEffect(() => {
    navigator.serviceWorker?.register("/sw.js").catch(() => {});  // without it the app works as before
  }, []);
  return null;
}
