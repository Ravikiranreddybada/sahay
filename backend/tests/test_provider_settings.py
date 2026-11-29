import pytest

from sahay.config import Settings
from sahay.main import check_settings


def _production_settings(provider):
    return Settings(
        _env_file=None,
        env="prod",
        dev_login=False,
        auth_secret="s" * 32,
        oidc_issuer="https://issuer.example",
        oidc_audience="sahay-api",
        database_url="postgresql://localhost/sahay",
        redis_url="rediss://localhost",
        cors_origins="https://example.com",
        llm_provider=provider,
        whatsapp_verify_token="unique-production-token",
        outbox_encryption_key="strong-outbox-encryption-key-for-tests",
    )


def test_i7_prod_rejects_auto_provider():
    with pytest.raises(RuntimeError, match="SAHAY_LLM_PROVIDER"):
        check_settings(_production_settings("auto"))


def test_i7_explicit_provider_boots():
    check_settings(_production_settings("anthropic"))
