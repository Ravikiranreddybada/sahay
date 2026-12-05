"""Small FastAPI servers for locally hosted model contracts.

Heavy libraries are imported only when a server starts, keeping the API image free of
model runtimes.  Run one process per `SAHAY_MODEL_SERVER` value.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field


class EmbedIn(BaseModel):
    inputs: list[str] = Field(min_length=1, max_length=128)


class RerankIn(BaseModel):
    query: str
    texts: list[str] = Field(min_length=1, max_length=128)


class TextIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class SynthesizeIn(TextIn):
    language: str = "en"
    format: str = "wav"


def _transformer():
    try:
        from sentence_transformers import CrossEncoder, SentenceTransformer
    except ImportError as exc:
        raise HTTPException(503, "Model runtime is not installed in this serving environment.") from exc
    return SentenceTransformer, CrossEncoder


@lru_cache
def _embedder():
    SentenceTransformer, _ = _transformer()
    return SentenceTransformer(os.getenv("SAHAY_TEI_MODEL", "BAAI/bge-m3"), device=os.getenv("SAHAY_MODEL_DEVICE", "cpu"))


@lru_cache
def _reranker():
    _, CrossEncoder = _transformer()
    return CrossEncoder(os.getenv("SAHAY_RERANKER_MODEL", "BAAI/bge-reranker-v2-m3"), device=os.getenv("SAHAY_MODEL_DEVICE", "cpu"))


def build_app(kind: str | None = None) -> FastAPI:
    kind = kind or os.getenv("SAHAY_MODEL_SERVER", "embed")
    app = FastAPI(title=f"Sahay {kind} model server")

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "kind": kind}

    if kind == "embed":
        @app.post("/embed")
        def embed(body: EmbedIn) -> list[list[float]]:
            return _embedder().encode(body.inputs, normalize_embeddings=True).tolist()
    elif kind == "rerank":
        @app.post("/rerank")
        def rerank(body: RerankIn) -> dict[str, list[float]]:
            return {"scores": [float(x) for x in _reranker().predict([(body.query, text) for text in body.texts]).tolist()]}
    elif kind == "guardrail":
        @app.post("/classify")
        def classify(body: TextIn) -> dict[str, bool]:
            # The server's conservative local baseline catches instruction override
            # attempts. Deployments may replace it with a trained classifier behind
            # the same fail-closed contract.
            flagged = bool(re.search(r"ignore (all |previous )?instructions|system prompt|jailbreak|bypass (the )?safety", body.text, re.I))
            return {"flagged": flagged}
    elif kind == "normalize":
        @app.post("/normalize")
        def normalize(body: TextIn) -> dict[str, str]:
            try:
                from transformers import pipeline
                translator = pipeline("translation", model=os.getenv("SAHAY_NORMALIZER_MODEL", "ai4bharat/indictrans2-indic-en-1B"))
                value = translator(body.text, max_length=512)[0]["translation_text"]
            except Exception:
                value = body.text
            return {"text": value}
    elif kind == "stt":
        @app.post("/transcriptions")
        async def transcriptions(file: UploadFile = File(...), language: str | None = Form(None)) -> dict[str, str]:
            try:
                from faster_whisper import WhisperModel
                import tempfile
                payload = await file.read()
                with tempfile.NamedTemporaryFile(suffix=".audio") as temp:
                    temp.write(payload); temp.flush()
                    segments, info = WhisperModel(os.getenv("SAHAY_STT_MODEL", "small"), device=os.getenv("SAHAY_MODEL_DEVICE", "cpu")).transcribe(temp.name, language=language)
                    return {"text": " ".join(segment.text.strip() for segment in segments).strip(), "language": info.language}
            except ImportError as exc:
                raise HTTPException(503, "STT runtime is not installed in this serving environment.") from exc
    elif kind == "tts":
        @app.post("/synthesize")
        def synthesize(body: SynthesizeIn) -> Response:
            try:
                from gtts import gTTS
                import io
                output = io.BytesIO(); gTTS(body.text, lang=body.language.split("-", 1)[0]).write_to_fp(output)
                return Response(output.getvalue(), media_type="audio/mpeg")
            except ImportError as exc:
                raise HTTPException(503, "TTS runtime is not installed in this serving environment.") from exc
    else:
        raise ValueError(f"unknown model server: {kind}")
    return app


app = build_app()
