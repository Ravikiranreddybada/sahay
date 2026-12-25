"""What an organisation prints around its reports: its address, its registration, who signs, and its logo.

Sahay cannot check any of it, so nothing is filled in for the organisation and a missing part stays missing.
"""

from __future__ import annotations

import base64
import binascii
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

MAX_LOGO_BYTES = 48_000  # the settings are read on each chat turn, so the logo must stay small
_DATA_URL = re.compile(r"data:image/(png|jpeg);base64,([A-Za-z0-9+/=]+)")
_STARTS = {"png": b"\x89PNG\r\n\x1a\n", "jpeg": b"\xff\xd8\xff"}


class Letterhead(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    address: str = Field("", max_length=200)
    phone: str = Field("", max_length=60)
    email: str = Field("", max_length=120)
    website: str = Field("", max_length=120)
    registration: str = Field("", max_length=120)
    signatory: str = Field("", max_length=80)
    signatory_title: str = Field("", max_length=100)
    signatory_registration: str = Field("", max_length=60)
    footer: str = Field("", max_length=200)
    logo: str = Field("", max_length=MAX_LOGO_BYTES * 4 // 3 + 40)

    @field_validator("address", "phone", "email", "website", "registration", "signatory", "signatory_title",
                     "signatory_registration", "footer")
    @classmethod
    def _one_line(cls, value: str) -> str:
        return "".join(c for c in " ".join(value.split()) if c.isprintable())

    @field_validator("logo")
    @classmethod
    def _small_picture(cls, value: str) -> str:
        """PNG or JPEG only. An SVG can hold a script, so it is refused."""
        if not value:
            return value
        match = _DATA_URL.fullmatch(value)
        if match is None:
            raise ValueError("Use a PNG or JPEG logo.")
        try:
            data = base64.b64decode(match[2], validate=True)
        except binascii.Error:
            raise ValueError("The logo cannot be read.") from None
        if not data.startswith(_STARTS[match[1]]) or len(data) > MAX_LOGO_BYTES:
            raise ValueError("Use a PNG or JPEG logo under 48 KB.")
        return value


def read(saved: dict[str, Any] | None) -> Letterhead:
    try:
        return Letterhead.model_validate(saved or {})
    except ValidationError:
        return Letterhead()
