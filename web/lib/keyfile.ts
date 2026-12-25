const MAX_KEY = 8_000; // the same limit as the API

/** The key inside a small text file: a PEM block, one plain line, or one NAME=key line. */
export function keyFrom(size: number, text: string): { key: string; problem: string } {
  const bad = (problem: string) => ({ key: "", problem });
  if (!size) return bad("This file is empty.");
  if (size > MAX_KEY) return bad("This file is too large for a key.");
  const pem = /-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z ]*PRIVATE KEY-----/.exec(text);
  if (pem) return { key: pem[0], problem: "" };
  const lines = text.split(/\r?\n/).map((x) => x.trim()).filter((x) => x && !x.startsWith("#"));
  if (lines.length !== 1) return bad("This file must hold one key only.");
  const key = lines[0].replace(/^(export\s+)?[A-Za-z_]\w*\s*=\s*(?=[^=\s])/, "").replace(/^(["'])(.*)\1$/, "$2");
  return /^[\x21-\x7e]+$/.test(key) ? { key, problem: "" } : bad("There is no key in this file.");
}
