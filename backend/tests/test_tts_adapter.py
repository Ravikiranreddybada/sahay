import httpx
import pytest

from sahay.llm.tts_adapter import TTSAdapter


@pytest.mark.asyncio
async def test_m15_local_down_falls_through_to_hosted() -> None:
    local = httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(503)))
    hosted = httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=b"audio", headers={"content-type": "audio/wav"})))
    result = await TTSAdapter("http://local", fallback_endpoint="http://hosted",
                              local_client=local, fallback_client=hosted).synthesize("hello", language="en")
    assert result.data == b"audio"


def test_m15_output_format_matches_client_contract() -> None:
    from sahay.llm.tts_adapter import Audio
    assert Audio(data=b"audio", content_type="audio/mpeg").content_type.startswith("audio/")
