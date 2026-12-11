"""Server voice input: offered only when a speech service is set; size, language and failures are handled."""

import tempfile

import pytest
from fastapi.testclient import TestClient

from sahay.config import get_settings
from sahay.llm import stt_adapter
from tests.test_phase_e_access import login


def make_client(mp, **env):
    mp.setenv("SAHAY_DATA_DIR", tempfile.mkdtemp(prefix="sahay-voice-"))
    mp.setenv("SAHAY_REMINDER_INTERVAL_S", "0")
    mp.setenv("SAHAY_IP_RATE_LIMIT_PER_MIN", "1000")
    for key, value in env.items():
        mp.setenv(key, value)
    get_settings.cache_clear()
    from sahay.main import create_app

    return TestClient(create_app(get_settings()))


@pytest.fixture
def mp():
    patch = pytest.MonkeyPatch()
    yield patch
    patch.undo()
    get_settings.cache_clear()


def post(client, headers, size=2_000_000, language="hi"):
    return client.post("/v1/media/transcriptions", headers=headers, data={"language": language},
                       files={"file": ("a.webm", b"x" * size, "audio/webm")})


def test_not_offered_without_a_service(mp):
    with make_client(mp) as client:
        h = login(client, "U1001")[1]
        assert client.get("/v1/media/voice", headers=h).json() == {"server": False}
        assert post(client, h, size=100).status_code == 503


def test_a_recording_larger_than_a_chat_request_is_transcribed(mp):
    heard = {}

    async def transcribe(self, audio, *, filename, language=None):
        heard.update(bytes=len(audio), language=language)
        return stt_adapter.Transcript("where is my order", "en")

    mp.setattr(stt_adapter.STTAdapter, "transcribe", transcribe)
    with make_client(mp, SAHAY_STT_ENDPOINT="http://127.0.0.1:1", SAHAY_RATE_LIMIT_PER_MIN="3") as client:
        h = login(client, "U1001")[1]
        assert client.get("/v1/media/voice", headers=h).json() == {"server": True}
        assert post(client, h).json() == {"text": "where is my order", "language": "en"}
        assert heard == {"bytes": 2_000_000, "language": "hi"}
        assert post(client, h, size=100, language="../etc").status_code == 422
        assert post(client, h, size=5_000_000).status_code == 413
        codes = [post(client, h, size=100).status_code for _ in range(5)]
        assert 429 in codes
