import { Check } from "@/components/Icons";
import { HeroAsk } from "./HeroAsk";
import s from "./home.module.css";

const at = (i: number) => ({ "--i": i }) as React.CSSProperties;

/** A written example with the shape of a real turn, and under it a field that asks the real assistant. */
export function HeroChat() {
  return (
    <div className={s.chat}>
      <div className={s.chatIn}>
        <figure>
          <figcaption className={s.chatHead}><b>Sunrise Hospital</b><span>Example conversation</span></figcaption>
          <div className={s.chatLog}>
            <p className={s.me} style={at(0)}>I need a heart doctor this week</p>
            <div className={s.it} style={at(1)}>
              <p>Dr. Ishaan Varma, cardiologist, has these times.</p>
              <ul><li>10:00, in clinic</li><li>16:30, by video</li></ul>
              <p className={s.from}><Check size={14} /> From: Appointment book</p>
            </div>
            <p className={s.me} style={at(2)}>Book the 10:00 one</p>
            <p className={s.it} style={at(3)}>Book Dr. Ishaan Varma at 10:00, in clinic, for ₹900? Nothing is booked until you say yes.</p>
          </div>
        </figure>
        <HeroAsk />
      </div>
    </div>
  );
}
