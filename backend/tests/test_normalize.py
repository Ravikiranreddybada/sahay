import httpx
import pytest

from sahay.rag.normalize import QueryNormalizer


@pytest.mark.asyncio
async def test_m16_hinglish_query_normalizes_before_embed() -> None:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"text": "book a vaccination appointment"})))
    result = await QueryNormalizer("http://normalize", client=client).normalize("vaccine ka slot book karo")
    assert result == "book a vaccination appointment"


@pytest.mark.asyncio
async def test_m16_normalizer_down_falls_back_to_raw_query() -> None:
    client = httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(503)))
    query = "vaccine ka slot book karo"
    assert await QueryNormalizer("http://normalize", client=client).normalize(query) == query
