"""Encrypted document intake: PDFs produce reviewable drafts, never automatic records."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet


class DocumentIntake:
    def __init__(self, root: Path, secret: str, max_bytes: int) -> None:
        self.root, self.secret, self.max_bytes = root, secret, max_bytes
        self.root.mkdir(parents=True, exist_ok=True)

    def _box(self, user_id: str) -> Fernet:
        key = base64.urlsafe_b64encode(hashlib.sha256(f"{self.secret}:{user_id}".encode()).digest())
        return Fernet(key)

    def _path(self, user_id: str, doc_id: str) -> Path:
        safe_user = hashlib.sha256(user_id.encode()).hexdigest()
        return self.root / safe_user / f"{doc_id}.json.enc"

    def draft(self, user_id: str, filename: str, content_type: str | None, data: bytes) -> dict[str, Any]:
        if len(data) > self.max_bytes:
            raise ValueError("Document upload too large.")
        if not data.startswith(b"%PDF-") or content_type not in {"application/pdf", "application/x-pdf", None}:
            raise ValueError("Only PDF documents are accepted.")
        try:
            import io

            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)[:50_000]
        except Exception as exc:
            raise ValueError("The PDF could not be read.") from exc
        if not text.strip():
            raise ValueError("No selectable text was found in this PDF.")
        doc_id = hashlib.sha256(data).hexdigest()[:24]
        record = {"id": doc_id, "filename": Path(filename or "document.pdf").name, "text": text,
                  "status": "draft", "kind": "lab_or_prescription"}
        target = self._path(user_id, doc_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self._box(user_id).encrypt(json.dumps(record).encode()))
        return {"id": doc_id, "filename": record["filename"], "text": text, "status": "draft",
                "notice": "Review this extracted draft. It is not saved to your health record until you confirm."}

    def confirm(self, user_id: str, doc_id: str) -> dict[str, Any]:
        target = self._path(user_id, doc_id)
        if not target.exists():
            raise KeyError(doc_id)
        record = json.loads(self._box(user_id).decrypt(target.read_bytes()))
        record["status"] = "confirmed"
        target.write_bytes(self._box(user_id).encrypt(json.dumps(record).encode()))
        return {"id": doc_id, "filename": record["filename"], "status": "confirmed", "text": record["text"]}
