"""Train a local encoder intent classifier from the synthetic training dataset."""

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
    parser.add_argument("--output", type=Path, default=Path("models/intent/classifier.json"))
    parser.add_argument("files", nargs="*", type=Path, default=[Path("models/intent/dataset.json")])
    args = parser.parse_args()
    if args.files[0].suffix == ".json":
        rows = json.loads(args.files[0].read_text())
        model = DistilledClassifier.train([(str(row["text"]), str(row["label"])) for row in rows if row.get("split") == "train"])
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(model.to_dict(), ensure_ascii=False, indent=2))
        count = sum(1 for row in rows if row.get("split") == "train")
    else:
        count = train(args.files, args.output)
    print(f"trained examples: {count}; accuracy not measured")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
