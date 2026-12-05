"""Delivery of one-time codes and consent receipts to a phone.

Only a local fake sender exists. A real provider (SMS or an approved WhatsApp
authentication template) implements ``OtpSender``; until one is configured, outside dev the
consent endpoints answer "not configured" and no message leaves the machine.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from ..config import Settings


class OtpSender(Protocol):
    async def send(self, phone: str, message: str) -> None: ...


class FakeOtpSender:
    """Development sender: keeps messages in memory and appends them to a local file."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.sent: list[dict[str, str]] = []

    def _append(self, row: dict[str, str]) -> None:
        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        self.path.chmod(0o600)

    async def send(self, phone: str, message: str) -> None:
        row = {"at": datetime.now(UTC).isoformat(), "phone": phone, "message": message}
        self.sent.append(row)
        if self.path is not None:
            await asyncio.to_thread(self._append, row)


def build_otp_sender(settings: Settings, data_dir: Path) -> OtpSender | None:
    choice = settings.otp_provider
    if choice == "auto":
        choice = "fake" if settings.env == "dev" else "none"
    if choice == "none":
        return None
    if choice == "fake":
        if settings.env != "dev":
            raise RuntimeError("SAHAY_OTP_PROVIDER=fake is only permitted in dev")
        return FakeOtpSender(data_dir / "fake_otp.jsonl")
    raise RuntimeError(f"unknown SAHAY_OTP_PROVIDER {choice!r}")
