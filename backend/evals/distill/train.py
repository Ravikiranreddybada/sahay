"""Train a local intent classifier from approved eval examples."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from sahay.llm.distilled_classifier import DistilledClassifier


def train(files: list[Path], destination: Path) -> int:
    examples = []
    for path in files:
        cases = yaml.safe_load(path.read_text()) or []
        for case in cases:
            if case.get("needs_review"):
                continue
            label = case.get("intent") or case.get("expect", {}).get("intent")
            if label:
                examples.extend((turn, label) for turn in case.get("turns", []))
    model = DistilledClassifier.train(examples)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(model.to_dict(), ensure_ascii=False, indent=2))
    return len(examples)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("../var/intent-classifier.json"))
    parser.add_argument("files", nargs="*", type=Path, default=[Path("evals/golden.yaml")])
    args = parser.parse_args()
    print(f"trained examples: {train(args.files, args.output)}; accuracy not evaluated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
