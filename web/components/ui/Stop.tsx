import Clover from "../Icons";

/** A whole-page message: what happened, and what the person can do now. */
export function Stop({ title, text, children }: { title: string; text: string; children: React.ReactNode }) {
  return (
    <main className="stop">
      <div>
        <Clover size={40} />
        <h1>{title}</h1>
        <p>{text}</p>
        <div className="row">{children}</div>
        <p className="muted">In an emergency, call 112.</p>
      </div>
    </main>
  );
}
