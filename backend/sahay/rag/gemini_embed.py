"""Dense vectors from the hosted Gemini embedding model. Off unless SAHAY_GEMINI_EMBEDDING_MODEL is set.

The model has no task setting: the task stands in the text, and a question and a document have different
prefixes. More than one input in one request gives ONE joined vector, so each text is one request.
Document vectors are kept in a small file, keyed by model and text, so a restart does not pay again.
A question is kept in memory only. A failed row stays zero: it matches nothing and keyword search answers.
"""

from __future__ import annotations

import hashlib
import logging
import sqlite3
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import numpy as np

log = logging.getLogger("sahay.rag")
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:embedContent"
DIM = 1024  # the size of the vector columns in PostgreSQL
PARALLEL = 4
QUESTIONS_KEPT = 256
DOCUMENT_TRIES = 4


class GeminiEmbedder:
    dim = DIM

    def __init__(self, model: str, api_key: str, *, keep_in: Path | None = None, timeout_s: float = 3.0, document_timeout_s: float = 30.0,
                 client: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        self.model, self.id = model, f"gemini:{model}:{DIM}"
        self._key, self._timeout_s, self._document_timeout_s = api_key, timeout_s, document_timeout_s
        self._client, self._sleep = client or httpx.Client(), sleep
        self._questions: OrderedDict[str, np.ndarray] = OrderedDict()
        self._lock = threading.Lock()
        self.failures = 0  # questions that got no vector; a benchmark must not count those as a result
        self._file = _VectorFile(keep_in, self.id) if keep_in else None

    def embed(self, texts: list[str]) -> np.ndarray:
        """Documents. The chunk text starts with its own headings, so there is no separate title."""
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        kept = self._file.read(texts) if self._file else {}
        todo = [i for i, text in enumerate(texts) if text not in kept]
        for i, text in enumerate(texts):
            if text in kept:
                out[i] = kept[text]
        if todo:
            with ThreadPoolExecutor(PARALLEL) as pool:
                rows = list(pool.map(lambda i: self._document(texts[i]), todo))
            for i, row in zip(todo, rows, strict=True):
                if row is not None:
                    out[i] = row
            if self._file:
                self._file.write({texts[i]: row for i, row in zip(todo, rows, strict=True) if row is not None})
        return out

    def embed_query(self, text: str) -> np.ndarray:
        with self._lock:
            if text in self._questions:
                self._questions.move_to_end(text)
                return self._questions[text]
        try:
            row = self._request(f"task: search result | query: {text}", self._timeout_s)
        except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
            log.warning("hosted embedding failed: %s", type(exc).__name__)
            self.failures += 1
            return np.zeros(DIM, dtype=np.float32)
        with self._lock:
            self._questions[text] = row
            while len(self._questions) > QUESTIONS_KEPT:
                self._questions.popitem(last=False)
        return row

    def _document(self, text: str) -> np.ndarray | None:
        for attempt in range(DOCUMENT_TRIES):
            try:
                return self._request(f"title: none | text: {text}", self._document_timeout_s)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in {429, 500, 503}:
                    break
            except httpx.TransportError:
                pass
            except (ValueError, TypeError, KeyError):
                break
            if attempt + 1 < DOCUMENT_TRIES:
                self._sleep(2.0 ** attempt)
        log.warning("a document chunk has no hosted embedding")
        return None

    def _request(self, text: str, timeout_s: float) -> np.ndarray:
        reply = self._client.post(ENDPOINT.format(model=self.model), headers={"x-goog-api-key": self._key}, timeout=timeout_s,
                                  json={"content": {"parts": [{"text": text}]}, "outputDimensionality": DIM})
        reply.raise_for_status()
        row = np.asarray(reply.json()["embedding"]["values"], dtype=np.float32)
        size = float(np.linalg.norm(row))
        if row.shape != (DIM,) or not np.isfinite(size) or size == 0:
            raise ValueError("the embedding has the wrong size")
        return row / size


class _VectorFile:
    """Vectors of published documents. Never give it a question or a client's text."""

    def __init__(self, path: Path, embedder_id: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path, self._id = path, embedder_id
        with self._open() as db:
            db.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, vector BLOB NOT NULL)")

    def _open(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=5)

    def _key(self, text: str) -> str:
        return hashlib.sha256(f"{self._id}\0{text}".encode()).hexdigest()

    def read(self, texts: list[str]) -> dict[str, np.ndarray]:
        found: dict[str, np.ndarray] = {}
        with self._open() as db:
            for text in texts:
                row = db.execute("SELECT vector FROM vectors WHERE key=?", (self._key(text),)).fetchone()
                if row and len(row[0]) == DIM * 4:
                    found[text] = np.frombuffer(row[0], dtype=np.float32)
        return found

    def write(self, rows: dict[str, np.ndarray]) -> None:
        with self._open() as db:
            db.executemany("INSERT OR REPLACE INTO vectors (key, vector) VALUES (?,?)",
                           [(self._key(text), row.astype(np.float32).tobytes()) for text, row in rows.items()])
