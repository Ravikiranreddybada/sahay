"""Provider-neutral speech-to-text HTTP adapter with hosted fallback."""

from __future__ import annotations

from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class Transcript:
    text: str
    language: str


class STTAdapter:
    def __init__(self, endpoint: str | None, *, fallback_endpoint: str | None = None,
                 timeout_s: float = 30.0, local_client: httpx.AsyncClient | None = None,
                 fallback_client: httpx.AsyncClient | None = None) -> None:
        self.endpoint, self.fallback_endpoint, self.timeout_s = endpoint, fallback_endpoint, timeout_s
        self.local_client, self.fallback_client = local_client, fallback_client

    async def transcribe(self, audio: bytes, *, filename: str, language: str | None = None) -> Transcript:
        for endpoint, client in ((self.endpoint, self.local_client), (self.fallback_endpoint, self.fallback_client)):
            if not endpoint:
                continue
            try:
                if client:
                    response = await client.post(f"{endpoint.rstrip('/')}/transcriptions", files={"file": (filename, audio)},
                                                 data={"language": language or ""}, timeout=self.timeout_s)
                else:
                    async with httpx.AsyncClient(timeout=self.timeout_s) as session:
                        response = await session.post(f"{endpoint.rstrip('/')}/transcriptions", files={"file": (filename, audio)},
                                                      data={"language": language or ""})
                response.raise_for_status()
                result = response.json()
                return Transcript(str(result["text"]), str(result.get("language") or language or "und"))
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                continue
        raise RuntimeError("all speech-to-text providers are unavailable")
