"""Eval cases from negative feedback.

Reviewed cases (the gate runs them): approve them on the Traces screen, then
    SAHAY_OPS_KEY=... python -m evals.feedback_drafts --pull https://the-api
which appends the new ones to evals/feedback_cases.yaml for you to read and commit.
Unreviewed drafts from a JSONL export: python -m evals.feedback_drafts INPUT OUTPUT
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx
import yaml

from sahay.agent.shadow import feedback_case_draft

CASES = Path(__file__).parent / "feedback_cases.yaml"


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


def add_cases(new: list[dict[str, Any]], path: Path = CASES) -> int:
    """Append the cases whose id is not in the file yet; the file's comments stay."""
    known = {c["id"] for c in yaml.safe_load(path.read_text()) or []}
    fresh = [c for c in new if c["id"] not in known]
    if fresh:
        text = path.read_text().rstrip("\n").removesuffix("[]").rstrip("\n")
        path.write_text(text + "\n" + yaml.safe_dump(fresh, sort_keys=False, allow_unicode=True))
    return len(fresh)


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--pull":
        response = httpx.get(f"{sys.argv[2].rstrip('/')}/v1/feedback/cases", headers={"x-ops-key": os.environ["SAHAY_OPS_KEY"]}, timeout=60)
        response.raise_for_status()
        print(f"added {add_cases(response.json())} case(s) to {CASES}")
        return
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
