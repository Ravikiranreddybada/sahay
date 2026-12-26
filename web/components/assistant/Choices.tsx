import { Check } from "@/components/Icons";
import type { Choice } from "@/lib/api";
import { doctorsOf } from "@/lib/choices";
import s from "./assistant.module.css";

const MODE_TEXT: Record<string, string> = { in_clinic: "In clinic", video: "Video" };
const initials = (name: string) => name.replace(/^Dr\.?\s+/, "").split(/\s+/).map((w) => w.charAt(0)).slice(0, 2).join("");

/** Times or visits, grouped by doctor. An offer ends with the next message: after that the cards only show what was offered. */
export function Choices({ choices, open, picked, onPick }: { choices: Choice[]; open: boolean; picked?: string; onPick: (choice: Choice) => void }) {
  return (
    <div className={s.doctors}>
      {doctorsOf(choices).map(({ name, slots }) => (
        <section key={name} className={s.doctor} aria-label={name}>
          <h3><span aria-hidden>{initials(name)}</span>{name}</h3>
          <ul aria-label={open ? "Choose one" : "Offered"}>
            {slots.map((slot) => (
              <li key={slot.send}>
                {open ? (
                  <button type="button" className={s.slot} aria-label={`${slot.action} ${slot.title}, ${slot.when}`} onClick={() => onPick(slot)}><Slot slot={slot} /><b aria-hidden>{slot.action}</b></button>
                ) : (
                  <div className={s.slot} data-picked={picked === slot.send || undefined}><Slot slot={slot} />{picked === slot.send && <b><Check size={15} /> Chosen</b>}</div>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function Slot({ slot }: { slot: Choice }) {
  const [day, time] = slot.when.split(", ");
  const detail = [slot.mode && (MODE_TEXT[slot.mode] ?? slot.mode), slot.fee && `₹${slot.fee}`].filter(Boolean).join(" · ");
  return <><small>{time ? day : ""}</small><strong>{time ?? day}</strong><small>{detail}</small></>;
}

