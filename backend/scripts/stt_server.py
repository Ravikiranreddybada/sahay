"""Self-hosted speech-to-text for SAHAY_STT_ENDPOINT, using faster-whisper. Audio is not written to disk.

    pip install faster-whisper fastapi uvicorn python-multipart
    SAHAY_STT_MODEL=small uvicorn stt_server:app --app-dir backend/scripts --port 8209
"""

from __future__ import annotations

import io
import os

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from faster_whisper import WhisperModel

app = FastAPI(title="Sahay speech-to-text")
model = WhisperModel(os.environ.get("SAHAY_STT_MODEL", "small"), device=os.environ.get("SAHAY_STT_DEVICE", "cpu"),
                     compute_type=os.environ.get("SAHAY_STT_COMPUTE", "int8"))


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/transcriptions")
def transcriptions(file: UploadFile = File(...), language: str = Form("")) -> dict[str, str]:
    try:
        segments, info = model.transcribe(io.BytesIO(file.file.read()), language=language or None, vad_filter=True)
        text = " ".join(s.text.strip() for s in segments).strip()
    except Exception as exc:  # an unreadable recording is the caller's error
        raise HTTPException(400, "The recording could not be read.") from exc
    return {"text": text, "language": info.language}
