"""How accurately the configured model reads the synthetic photo set, field by field.

    python evals/photo_set.py DIR            # needs Pillow
    SAHAY_LLM_PROVIDER=vllm ... python -m evals.photo_benchmark DIR
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import statistics
import time
from pathlib import Path
from typing import Any

from sahay.config import get_settings
from sahay.health.extract import ExtractionUnavailable, can_read_photos, extract
from sahay.llm.router import ModelRouter


def _norm(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float | int):
        return f"{float(value):g}"
    return re.sub(r"[^a-z0-9%<>./]", "", str(value).lower().removeprefix("tab ").removeprefix("tab. "))


def score(expected: list[dict], got: list[dict], key: str, fields: tuple[str, ...]) -> dict[str, int]:
    out = {"rows": len(expected), "found": 0, "extra": 0, "fields": 0, "right": 0, "invented": 0}
    left = list(got)
    for want in expected:
        match = next((g for g in left if _norm(g[key]) == _norm(want[key])), None)
        if match is None:
            continue
        left.remove(match)
        out["found"] += 1
        for field in fields:
            if want[field] is None:
                # filled in something that is not on the page (repeating a number from the product name is not that)
                out["invented"] += bool(_norm(match[field])) and _norm(match[field]) not in _norm(want[key])
            else:
                out["fields"] += 1
                out["right"] += _norm(match[field]) == _norm(want[field])
    out["extra"] = len(left)
    return out


async def run(folder: Path, verbose: bool) -> dict[str, Any]:
    router = ModelRouter(get_settings())
    if not can_read_photos(router):
        raise SystemExit("The offline engine cannot read photos: set SAHAY_LLM_PROVIDER.")
    labels = json.loads((folder / "labels.json").read_text())
    totals = {"medicines": dict.fromkeys(("rows", "found", "extra", "fields", "right", "invented"), 0),
              "results": dict.fromkeys(("rows", "found", "extra", "fields", "right", "invented"), 0)}
    failed, seconds = 0, []
    for name, want in labels.items():
        started = time.perf_counter()
        try:
            got = (await extract(router, image=("image/jpeg", (folder / name).read_bytes()))).model_dump()
        except ExtractionUnavailable:
            failed += 1
            got = {"medicines": [], "results": []}
        seconds.append(time.perf_counter() - started)
        for part, key, fields in (("medicines", "name", ("strength", "frequency")),
                                  ("results", "test", ("value", "unit", "ref_low", "ref_high", "date"))):
            part_score = score(want[part], got[part], key, fields)
            for k, v in part_score.items():
                totals[part][k] += v
            if verbose and (part_score["found"] < part_score["rows"] or part_score["right"] < part_score["fields"]):
                print(name, part, "\n  want", want[part], "\n  got ", got[part])
    return {"images": len(labels), "unreadable_replies": failed, "model": router._model_for("smart"),
            "median_s": round(statistics.median(seconds), 1), **totals}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    print(json.dumps(asyncio.run(run(args.folder, args.verbose)), indent=2))
