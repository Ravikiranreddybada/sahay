"""Encrypted document intake: PDFs produce reviewable drafts, never automatic records."""
from __future__ import annotations

import base64
import hashlib
import json
import urllib.request
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet

from .extract import Extraction, as_text
from .fhir import is_bundle


class DocumentIntake:
    def __init__(self, root: Path, secret: str, max_bytes: int, ocr_endpoint: str | None = None) -> None:
        self.root, self.secret, self.max_bytes, self.ocr_endpoint = root, secret, max_bytes, ocr_endpoint
        self.root.mkdir(parents=True, exist_ok=True)

    def _box(self, user_id: str) -> Fernet:
        key = base64.urlsafe_b64encode(hashlib.sha256(f"{self.secret}:{user_id}".encode()).digest())
        return Fernet(key)

    def _path(self, user_id: str, doc_id: str) -> Path:
        safe_user = hashlib.sha256(user_id.encode()).hexdigest()
        return self.root / safe_user / f"{doc_id}.json.enc"

    def _read_photo(self, content_type: str | None, data: bytes) -> str:
        if not self.ocr_endpoint:
            raise ValueError("Photo reading is not available here yet. Please upload a PDF.")
        try:
            payload = json.dumps({"image_base64": base64.b64encode(data).decode(), "content_type": content_type}).encode()
            request = urllib.request.Request(self.ocr_endpoint.rstrip("/") + "/ocr", data=payload,
                                             headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=15) as response:
                return str(json.loads(response.read()).get("text", ""))[:50_000]
        except Exception as exc:
            raise ValueError("The photo could not be read.") from exc

    def export(self, user_id: str) -> list[dict[str, Any]]:
        folder = self._path(user_id, "x").parent
        box = self._box(user_id)
        return [json.loads(box.decrypt(f.read_bytes())) for f in sorted(folder.glob("*.json.enc"))]

    def erase(self, user_id: str) -> int:
        folder = self._path(user_id, "x").parent
        files = list(folder.glob("*.json.enc"))
        for f in files:
            f.unlink(missing_ok=True)
        return len(files)

    def kind_of(self, content_type: str | None, data: bytes) -> str:
        """'pdf', 'image' or 'fhir', by declared type and content; anything else is refused."""
        if len(data) > self.max_bytes:
            raise ValueError("Document upload too large.")
        if content_type in {"application/fhir+json", "application/json"} and is_bundle(data):
            return "fhir"
        is_pdf = data.startswith(b"%PDF-") and content_type in {"application/pdf", "application/x-pdf", None}
        is_image = (content_type, data[:4]) in {("image/png", b"\x89PNG"), ("image/webp", b"RIFF")} or (
            content_type == "image/jpeg" and data.startswith(b"\xff\xd8\xff"))
        if not is_pdf and not is_image:
            raise ValueError("Upload a PDF, a JPEG, PNG, or WebP photo, or a FHIR bundle (.json).")
        return "image" if is_image else "pdf"

    def pdf_text(self, data: bytes) -> str:
        try:
            import io

            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(data))
            return "\n".join((page.extract_text() or "") for page in reader.pages)[:50_000]
        except Exception as exc:
            raise ValueError("The PDF could not be read.") from exc

    def draft(self, user_id: str, filename: str, content_type: str | None, data: bytes,
              found: Extraction | None = None) -> dict[str, Any]:
        """`found` is what a model read from it; the picture itself is never stored."""
        kind = self.kind_of(content_type, data)
        if kind == "fhir":
            text = as_text(found) if found else ""
        elif kind == "pdf":
            text = self.pdf_text(data)
        else:
            text = as_text(found) if found else self._read_photo(content_type, data)
        if not text.strip():
            raise ValueError("No readable text was found in this document.")
        doc_id = hashlib.sha256(data).hexdigest()[:24]
        record = {"id": doc_id, "filename": Path(filename or "document.pdf").name, "text": text,
                  "status": "draft", "kind": found.kind if found else "lab_or_prescription"}
        target = self._path(user_id, doc_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self._box(user_id).encrypt(json.dumps(record).encode()))
        return {"id": doc_id, "filename": record["filename"], "text": text, "status": "draft",
                "rows": found.model_dump() if found else None,
                "notice": "Review this extracted draft. It is not saved to your health record until you confirm."}

    def confirm(self, user_id: str, doc_id: str) -> dict[str, Any]:
        target = self._path(user_id, doc_id)
        if not target.exists():
            raise KeyError(doc_id)
        record = json.loads(self._box(user_id).decrypt(target.read_bytes()))
        record["status"] = "confirmed"
        target.write_bytes(self._box(user_id).encrypt(json.dumps(record).encode()))
        return {"id": doc_id, "filename": record["filename"], "status": "confirmed", "text": record["text"]}
