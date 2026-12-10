"""Create label-preserving code-mixed intent probes from licensed parallel lexicons."""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections.abc import Iterable
from pathlib import Path


def load_lexicon(path: Path) -> dict[str, str]:
    """Load reviewed English-to-Hinglish phrase pairs exported from a licensed corpus."""
    pairs: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.reader(handle, delimiter="\t"):
            if len(row) >= 2 and row[0].strip() and row[1].strip():
                pairs[row[0].strip().casefold()] = row[1].strip()
    return pairs


def augment_examples(examples: Iterable[tuple[str, str]], lexicon: dict[str, str]) -> list[tuple[str, str]]:
    """Substitute recognized terms, retain the inherited label, and de-duplicate."""
    training = list(examples)
    existing = {_canonical(text) for text, _ in training}
    augmented: list[tuple[str, str]] = []
    for text, label in training:
        for english, hinglish in lexicon.items():
            if not re.search(rf"\b{re.escape(english)}\b", text, flags=re.IGNORECASE):
                continue
            candidate = re.sub(rf"\b{re.escape(english)}\b", hinglish, text, count=1, flags=re.IGNORECASE)
            normalized = _canonical(candidate)
            if normalized not in existing:
                existing.add(normalized)
                augmented.append((candidate, label))
    return augmented


def _canonical(text: str) -> str:
    return " ".join(text.casefold().split())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--examples", type=Path, required=True, help="JSON array of {text,label} rows")
    parser.add_argument("--lexicon", type=Path, required=True, help="Reviewed TSV exported from licensed parallel data")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    examples = json.loads(args.examples.read_text())
    rows = [(item["text"], item["label"]) for item in examples]
    augmented = augment_examples(rows, load_lexicon(args.lexicon))
    args.output.write_text(json.dumps([{"text": text, "label": label} for text, label in augmented],
                                      ensure_ascii=False, indent=2))
    print(f"wrote {len(augmented)} distinct augmented examples; source license review remains required")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
