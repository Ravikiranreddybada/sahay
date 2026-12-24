"""Checks what an owner typed for a connection. An error names the field and never repeats the value."""

from __future__ import annotations

from .catalog import PROVIDERS

MAX_SECRET = 8_000


class FormError(ValueError):
    pass


def _ai(provider: str, config: dict[str, str]) -> dict[str, str]:
    models = PROVIDERS[provider].models
    chosen = {tier: config.get(tier) or models[0] for tier in ("fast", "smart")}
    if any(model not in models for model in chosen.values()):
        raise FormError("Choose a model from the list.")
    return chosen


def clean(provider_id: str, config: dict[str, str], secret: str) -> tuple[dict[str, str], str]:
    provider = PROVIDERS.get(provider_id)
    if provider is None or provider.state != "ready":
        raise FormError("This service cannot be connected.")
    secret = secret.strip()
    if not secret and not provider.key_optional:
        raise FormError("Paste the key first.")
    if len(secret) > MAX_SECRET or not secret.isascii():
        raise FormError("This does not look like a key.")
    if provider.kind == "ai":
        return _ai(provider_id, config), secret
    return {}, secret
