"""Build review-only eval cases from negative feedback JSONL exports."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from sahay.agent.shadow import feedback_case_draft


def drafts_from_feedback(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    drafts = []
    for row in rows:
        rating = int(row["rating"])
        if rating < 1 or rating > 5:
            raise ValueError("feedback rating must be between 1 and 5")
        if rating <= 2:
            text, intent = str(row["text"]).strip(), str(row["intent"]).strip()
            if text and intent:
                drafts.append(feedback_case_draft(text, intent, rating=rating))
    return drafts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="feedback JSONL input")
    parser.add_argument("output", type=Path, help="review-only JSONL draft output")
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.input.read_text().splitlines() if line.strip()]
    drafts = drafts_from_feedback(rows)
    args.output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in drafts))
    print(f"wrote {len(drafts)} needs_review drafts to {args.output}")


if __name__ == "__main__":
    main()
