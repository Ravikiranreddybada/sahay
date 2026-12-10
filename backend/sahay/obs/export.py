"""De-identified event export with a filesystem sink; disabled unless explicitly enabled."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class LocalEventExporter:
    def __init__(self, path: Path, salt: str, enabled: bool = False) -> None:
        self.path, self.salt, self.enabled = path, salt, enabled
    def emit(self, event: dict[str, Any]) -> bool:
        if not self.enabled:
            return False
        user_id = str(event.pop("user_id", ""))
        clean = {k: v for k, v in event.items() if k not in {"query", "body", "phone", "message", "text"}}
        clean["user"] = hashlib.sha256(f"{self.salt}:{user_id}".encode()).hexdigest()[:20]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(clean, sort_keys=True) + "\n")
        return True

def triage_feedback(rows: list[dict[str, Any]]) -> dict[str, int]:
    return {"positive": sum(r.get("rating") == 1 for r in rows), "negative": sum(r.get("rating") == -1 for r in rows), "neutral": sum(r.get("rating") == 0 for r in rows)}
