"""Provider-neutral text-to-speech HTTP adapter with hosted fallback."""

from __future__ import annotations

from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class Audio:
    data: bytes
    content_type: str


class TTSAdapter:
    def __init__(self, endpoint: str | None, *, fallback_endpoint: str | None = None,
                 timeout_s: float = 30.0, local_client: httpx.AsyncClient | None = None,
                 fallback_client: httpx.AsyncClient | None = None) -> None:
        self.endpoint, self.fallback_endpoint, self.timeout_s = endpoint, fallback_endpoint, timeout_s
        self.local_client, self.fallback_client = local_client, fallback_client

    async def synthesize(self, text: str, *, language: str, output_format: str = "wav") -> Audio:
        if output_format not in {"wav", "mp3", "ogg"}:
            raise ValueError("output_format must be wav, mp3, or ogg")
        for endpoint, client in ((self.endpoint, self.local_client), (self.fallback_endpoint, self.fallback_client)):
            if not endpoint:
                continue
            try:
                if client:
                    response = await client.post(f"{endpoint.rstrip('/')}/synthesize", json={"text": text, "language": language,
                                                    "format": output_format}, timeout=self.timeout_s)
                else:
                    async with httpx.AsyncClient(timeout=self.timeout_s) as session:
                        response = await session.post(f"{endpoint.rstrip('/')}/synthesize", json={"text": text,
                                                        "language": language, "format": output_format})
                response.raise_for_status()
                content_type = response.headers.get("content-type", "application/octet-stream").split(";", 1)[0]
                if not content_type.startswith("audio/"):
                    raise ValueError("TTS provider returned a non-audio response")
                return Audio(response.content, content_type)
            except (httpx.HTTPError, ValueError):
                continue
        raise RuntimeError("all text-to-speech providers are unavailable")
