"use client";
import { useId, useState } from "react";
import { Chevron } from "../Icons";

/** A table row that opens its details below itself. The first cell holds the button, so the keyboard can use it. */
export function DrillRow({ name, sub, cells, span, children, label }: {
  name: React.ReactNode; sub?: React.ReactNode; cells: React.ReactNode; span: number; children: React.ReactNode; label?: string;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <>
      <tr className="drill-row" data-open={open}>
        <td>
          <button type="button" className="drill" aria-expanded={open} aria-controls={open ? id : undefined} aria-label={label} onClick={() => setOpen(!open)}>
            <Chevron size={15} /><span>{name}{sub && <span className="cell-sub">{sub}</span>}</span>
          </button>
        </td>
        {cells}
      </tr>
      {open && <tr className="drill-more"><td colSpan={span} id={id}><div>{children}</div></td></tr>}
    </>
  );
}
