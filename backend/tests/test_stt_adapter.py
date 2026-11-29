import httpx
import pytest

from sahay.llm.stt_adapter import STTAdapter


@pytest.mark.asyncio
async def test_m14_local_down_falls_through_to_hosted() -> None:
    local = httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(503)))
    hosted = httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"text": "namaste", "language": "hi"})))
    result = await STTAdapter("http://local", fallback_endpoint="http://hosted",
                              local_client=local, fallback_client=hosted).transcribe(b"audio", filename="clip.wav")
    assert result.text == "namaste"


def test_m14_transcript_language_tagged() -> None:
    from sahay.llm.stt_adapter import Transcript
    assert Transcript(text="namaste", language="hi").language == "hi"
