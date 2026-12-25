"use client";
import { useState } from "react";
import { Send } from "@/components/Icons";
import { askSahay } from "./TryButton";
import s from "./home.module.css";

const TASKS = [["Book an appointment", "Find a cardiologist"], ["Refill a medicine", "Refill Glycomet 500"], ["Ask about a condition", "What is high blood pressure?"], ["See visiting hours", "What are the visiting hours?"]];
const MAX_QUESTION = 300;

/** Sends the question to the assistant panel. The text stays out of the address, because it can be about health. */
export function HeroAsk() {
  const [text, setText] = useState("");
  return (
    <div className={s.ask}>
      <form onSubmit={(e) => {
        e.preventDefault();
        const question = text.trim();
        if (!question) return;
        askSahay(e.currentTarget.querySelector("input")!, question);
        setText("");
      }}>
        <input value={text} maxLength={MAX_QUESTION} aria-label="Ask Sunrise Hospital" placeholder="Ask your own question" autoComplete="off" onChange={(e) => setText(e.target.value)} />
        <button type="submit" aria-label="Ask" disabled={!text.trim()}><Send size={18} /></button>
      </form>
      <div className={s.tasks}>{TASKS.map(([label, q]) => <button key={label} type="button" onClick={(e) => askSahay(e.currentTarget, q)}>{label}</button>)}</div>
    </div>
  );
}
