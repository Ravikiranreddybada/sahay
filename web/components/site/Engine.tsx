"use client";
import { useState } from "react";
import s from "./engine.module.css";

const NODES = [
  { id: "guard_in", name: "Guard", text: "Hides personal data and looks for an emergency. Fixed rules run first. A model check can add an emergency, never remove one." },
  { id: "classify", name: "Understand", text: "Finds what the person wants." },
  { id: "plan_tools", name: "Read records", text: "Calls only the tools this organisation switched on." },
  { id: "confirm", name: "Ask first", text: "Stops until the person says yes." },
  { id: "retrieve", name: "Find documents", text: "Searches this organisation's documents by exact words and by similar words." },
  { id: "answer", name: "Write", text: "Drafts an answer from the records and documents." },
  { id: "verify", name: "Check", text: "Compares the draft with its sources. A bad draft is written again once." },
  { id: "finalize", name: "Reply", text: "Sends the answer with its sources, and saves the trace." },
];
const PATHS = [
  { id: "question", label: "A question", runs: ["guard_in", "classify", "plan_tools", "retrieve", "answer", "verify", "finalize"], note: "“What are the visiting hours?” goes through the documents and the check." },
  { id: "booking", label: "A booking", runs: ["guard_in", "classify", "plan_tools", "confirm", "finalize"], note: "“The 10:00 one” becomes a card with the doctor, the time and the fee. It waits for a yes. Then it runs once." },
  { id: "emergency", label: "An emergency", runs: ["guard_in", "finalize"], note: "“He can't breathe” matches a fixed rule, so the guidance comes at once and no model runs." },
];

/** The real steps of backend/sahay/agent/graph.py, and the ones each kind of message uses. */
export function Engine() {
  const [id, setId] = useState(PATHS[0].id);
  const path = PATHS.find((p) => p.id === id)!;
  return (
    <div className={s.engine}>
      <div className={s.pick} role="group" aria-label="Kind of message">
        {PATHS.map((p) => <button key={p.id} type="button" aria-pressed={p.id === id} onClick={() => setId(p.id)}>{p.label}</button>)}
      </div>
      <p className={s.note} aria-live="polite">{path.note}</p>
      <ol className={s.nodes} key={id}>
        {NODES.map((n) => {
          const order = path.runs.indexOf(n.id);
          return (
            <li key={n.id} data-on={order >= 0} style={{ "--n": Math.max(order, 0) } as React.CSSProperties}>
              <b>{n.name}{order < 0 && <span className={s.skip}> (not used)</span>}</b><span>{n.text}</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
