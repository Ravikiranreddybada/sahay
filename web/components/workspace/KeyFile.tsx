"use client";
import { useId, useState } from "react";
import { keyFrom } from "@/lib/keyfile";
import c from "@/components/console/console.module.css";
import s from "./workspace.module.css";

/** Reads a key from a file on this computer into the form. The file itself is not sent or kept. */
export function KeyFile({ onKey }: { onKey: (key: string) => void }) {
  const [said, setSaid] = useState("");
  const id = useId();
  async function read(input: HTMLInputElement) {
    const file = input.files?.[0];
    input.value = ""; // the same file can be chosen again
    if (!file) return;
    const found = keyFrom(file.size, file.size > 20_000 ? "" : await file.text());
    if (found.key) onKey(found.key);
    setSaid(found.key ? `The key from ${file.name} is in the form. Press Save and test.` : found.problem);
  }
  return (
    <div className={s.row}>
      <label htmlFor={id} className={s.file}>Or load the key from a file
        <input id={id} type="file" accept=".pem,.key,.txt,.env,text/plain" onChange={(e) => void read(e.target)} /></label>
      <span role="status" className={said ? c.muted : "sr-only"}>{said}</span>
    </div>
  );
}
