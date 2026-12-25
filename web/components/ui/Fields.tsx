import { readable } from "@/lib/format";

const title = (key: string) => { const s = key.replace(/_/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };
const isEmpty = (v: unknown) => v === null || v === undefined || v === "" || (Array.isArray(v) && !v.length) || (typeof v === "object" && !Array.isArray(v) && !Object.keys(v as object).length);

function Value({ value }: { value: unknown }) {
  if (typeof value === "boolean") return <>{value ? "Yes" : "No"}</>;
  if (Array.isArray(value)) return <ul>{value.map((v, i) => <li key={i}><Value value={v} /></li>)}</ul>;
  if (typeof value === "object" && value) return <Fields data={value as Record<string, unknown>} />;
  return <>{readable(String(value))}</>;
}

/** A record for a person to read: names and values in place of raw JSON. Empty fields are left out. */
export function Fields({ data }: { data: Record<string, unknown> }) {
  const rows = Object.entries(data).filter(([, v]) => !isEmpty(v));
  if (!rows.length) return <p className="muted">Nothing recorded.</p>;
  return <dl className="fields">{rows.map(([k, v]) => <div key={k}><dt>{title(k)}</dt><dd><Value value={v} /></dd></div>)}</dl>;
}
