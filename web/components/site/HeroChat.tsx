import Link from "next/link";
import { Check } from "@/components/Icons";
import { demoLink } from "@/lib/orgs";
import s from "./home.module.css";

const TASKS = [["Book an appointment", "Find a cardiologist"], ["Refill a medicine", "Refill Glycomet 500"], ["Ask about a condition", "What is high blood pressure?"], ["See visiting hours", "What are the visiting hours?"]];
const at = (i: number) => ({ "--i": i }) as React.CSSProperties;

/** A written example with the shape of a real turn. Its buttons open the real assistant. */
export function HeroChat() {
  return (
    <figure className={s.chat}>
      <div className={s.chatHead}><b>Sunrise Hospital</b><span>AI assistant · demo</span></div>
      <div className={s.chatLog}>
        <p className={s.me} style={at(0)}>I need a heart doctor this week</p>
        <div className={s.it} style={at(1)}>
          <p>Dr. Ishaan Varma, cardiologist, has these times.</p>
          <ul><li>10:00, in clinic</li><li>16:30, by video</li></ul>
          <p className={s.from}><Check size={14} /> From: Appointment book</p>
        </div>
        <p className={s.me} style={at(2)}>Book the 10:00 one</p>
        <div className={s.it} style={at(3)}>
          <p>Book Dr. Ishaan Varma at 10:00, in clinic, for ₹900?</p>
          <p className={s.choice}><span>Yes, go ahead</span><span>No</span></p>
        </div>
      </div>
      <figcaption>
        <span>An example. Try the real one:</span>
        <span className={s.tasks}>{TASKS.map(([label, q]) => <Link key={label} href={demoLink("sunrise", q)}>{label}</Link>)}</span>
      </figcaption>
    </figure>
  );
}
