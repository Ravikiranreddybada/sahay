"""Checks what an owner typed for a connection. An error names the field and never repeats the value."""

from __future__ import annotations

import re

from .catalog import PROVIDERS, Field
from .fhir import algorithm
from .outbound import OutboundError, check_url

MAX_SECRET = 8_000
MAX_FIELD = 300
_ID = re.compile(r"[\w.:/@+=-]{1,200}", re.ASCII)


class FormError(ValueError):
    pass


def _ai(provider: str, config: dict[str, str]) -> dict[str, str]:
    models = PROVIDERS[provider].models
    chosen = {tier: config.get(tier) or models[0] for tier in ("fast", "smart")}
    if any(model not in models for model in chosen.values()):
        raise FormError("Choose a model from the list.")
    return chosen


def _field(field: Field, value: str) -> str:
    value = value.strip()
    if field.choices:
        value = value or field.choices[0][0]
        if value not in {choice for choice, _ in field.choices}:
            raise FormError(f"{field.label}: choose one from the list.")
        return value
    if not value or len(value) > MAX_FIELD:
        raise FormError(f"{field.label}: fill in this field.")
    if field.id.endswith("_url"):
        try:
            return check_url(value)
        except OutboundError:
            raise FormError(f"{field.label}: use a public https address without a question mark.") from None
    if not _ID.fullmatch(value):
        raise FormError(f"{field.label}: use letters, numbers and simple signs only.")
    return value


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
    config = {field.id: _field(field, config.get(field.id, "")) for field in provider.fields}
    if provider.sign_in == "signed_token":
        try:
            algorithm(secret)
        except ValueError:
            raise FormError("Paste a private key in PEM form: RSA with 2048 bits or more, or EC P-384, without a password.") from None
    return config, secret
