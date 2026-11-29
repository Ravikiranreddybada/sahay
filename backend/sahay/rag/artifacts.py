"""Content-addressed, immutable knowledge-base index artifacts."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Any

from .chunker import Chunk


def artifact_version(chunks: list[Chunk], *, embedder_id: str) -> str:
    canonical = json.dumps({"embedder_id": embedder_id,
                            "chunks": [asdict(c) for c in sorted(chunks, key=lambda row: row.id)]},
                           sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def make_artifact(chunks: list[Chunk], *, embedder_id: str) -> tuple[bytes, str]:
    version = artifact_version(chunks, embedder_id=embedder_id)
    payload = json.dumps({"kb_version": version, "embedder_id": embedder_id,
                          "chunks": [asdict(c) for c in sorted(chunks, key=lambda row: row.id)]},
                         sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return payload, version


class IndexArtifactStore:
    def __init__(self, client: Any, bucket: str) -> None:
        self.client = client
        self.bucket = bucket

    def publish(self, chunks: list[Chunk], *, embedder_id: str) -> str:
        payload, version = make_artifact(chunks, embedder_id=embedder_id)
        self.client.put_object(Bucket=self.bucket, Key=f"kb/{version}.json", Body=payload,
                               ContentType="application/json", Metadata={"kb-version": version})
        return version

    def load(self, version: str) -> dict[str, Any]:
        response = self.client.get_object(Bucket=self.bucket, Key=f"kb/{version}.json")
        artifact = json.loads(response["Body"].read())
        chunks = [Chunk(**row) for row in artifact["chunks"]]
        expected = artifact_version(chunks, embedder_id=artifact["embedder_id"])
        if expected != version or artifact.get("kb_version") != version:
            raise ValueError("index artifact hash verification failed")
        return artifact
