"use client";
import { Command } from "cmdk";
import { useEffect, useRef, useState } from "react";
import { Search } from "@/components/Icons";

export type Choice = { id: string; label: string; hint?: string; icon?: React.ReactNode; run: () => void };
export type ChoiceGroup = { heading: string; items: Choice[] };
type Words = { open: string; placeholder: string; empty: string };

/** One search over every place and action: Command+K or Control+K. A native dialog holds the focus. */
export function CommandMenu({ groups, words, className = "cmd-open" }: { groups: ChoiceGroup[]; words: Words; className?: string }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const [keys, setKeys] = useState("");
  useEffect(() => { setKeys(/Mac|iPhone|iPad/.test(navigator.userAgent) ? "⌘K" : "Ctrl K"); }, []);
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.metaKey || event.ctrlKey)) return;
      event.preventDefault();
      setOpen((now) => !now);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  useEffect(() => {
    if (!open) { dialog.current?.close(); return; }
    dialog.current?.showModal();
    dialog.current?.querySelector("input")?.focus(); // autoFocus runs before the dialog is on the screen
  }, [open]);

  const choose = (item: Choice) => { setOpen(false); item.run(); };
  return (
    <>
      <button type="button" className={className} aria-haspopup="dialog" aria-label={words.open} onClick={() => setOpen(true)}>
        <Search size={17} /><span>{words.open}</span>{keys && <kbd>{keys}</kbd>}
      </button>
      <dialog ref={dialog} className="cmd" aria-label={words.open} onClose={() => setOpen(false)}
        onClick={(event) => { if (event.target === event.currentTarget) setOpen(false); }}>
        {open && (
          <Command label={words.open} loop>
            <div className="cmd-field"><Search size={19} /><Command.Input placeholder={words.placeholder} /><kbd>Esc</kbd></div>
            <Command.List>
              <Command.Empty>{words.empty}</Command.Empty>
              {groups.filter((g) => g.items.length).map((g) => (
                <Command.Group key={g.heading} heading={g.heading}>
                  {g.items.map((item) => (
                    <Command.Item key={item.id} value={`${item.label} ${item.id}`} keywords={item.hint ? [item.hint] : undefined} onSelect={() => choose(item)}>
                      {item.icon}<span>{item.label}</span>{item.hint && <small>{item.hint}</small>}
                    </Command.Item>
                  ))}
                </Command.Group>
              ))}
            </Command.List>
          </Command>
        )}
      </dialog>
    </>
  );
}
