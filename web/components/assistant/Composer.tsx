"use client";
import { useState } from "react";
import { Send } from "@/components/Icons";
import { MESSAGE_LIMIT } from "./useAssistant";
import s from "./assistant.module.css";

type Props = { name: string; busy: boolean; box: React.RefObject<HTMLTextAreaElement | null>; onSend: (text: string) => boolean };

/** One field that grows with the text. The person can write the next question while an answer arrives. */
export function Composer({ name, busy, box, onSend }: Props) {
  const [text, setText] = useState("");
  const submit = () => { if (onSend(text)) setText(""); };
  return (
    <form className={s.composer} onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <textarea ref={box} rows={1} value={text} maxLength={MESSAGE_LIMIT} aria-label={`Message ${name}`} placeholder="Type a question"
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }} />
      <button type="submit" className={s.send} aria-label="Send" disabled={busy || !text.trim()}><Send size={20} /></button>
    </form>
  );
}
