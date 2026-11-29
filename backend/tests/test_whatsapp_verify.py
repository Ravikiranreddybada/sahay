from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from sahay.config import Settings
from sahay.main import check_settings, wa_verify


def test_s8_default_verify_token_rejected_in_prod():
    for token in ('', 'sahay-dev-verify'):
        settings = Settings(env='prod', dev_login=False, auth_secret='s' * 32, oidc_issuer='https://issuer.example',
                            oidc_audience='api', database_url='postgresql://localhost/sahay', redis_url='rediss://localhost',
                            cors_origins='https://example.com', llm_provider='anthropic', whatsapp_verify_token=token)
        with pytest.raises(RuntimeError, match='SAHAY_WHATSAPP_VERIFY_TOKEN'):
            check_settings(settings)


@pytest.mark.asyncio
async def test_s8_wrong_token_returns_403():
    req = SimpleNamespace(query_params={'hub.mode': 'subscribe', 'hub.verify_token': 'wrong'},
                          app=SimpleNamespace(state=SimpleNamespace(settings=Settings(whatsapp_verify_token='correct'))))
    with pytest.raises(HTTPException) as exc:
        await wa_verify(req)
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_s8_right_token_returns_challenge():
    req = SimpleNamespace(query_params={'hub.mode': 'subscribe', 'hub.verify_token': 'correct', 'hub.challenge': '42'},
                          app=SimpleNamespace(state=SimpleNamespace(settings=Settings(whatsapp_verify_token='correct'))))
    assert (await wa_verify(req)).body == b'42'
