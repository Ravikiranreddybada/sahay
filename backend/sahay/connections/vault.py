"""Encrypts the secrets of clients. The database holds only the sealed text.

The organisation and the connection are inside the encrypted text and are checked when it is opened, so
a sealed secret that is copied to another client's row does not open there.
"""

from __future__ import annotations

import base64
import hashlib
import json

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from ..config import Settings


class VaultError(Exception):
    """The secret cannot be opened. The reason is fixed text and never holds the secret."""


class Vault:
    def __init__(self, keys: list[bytes]) -> None:
        try:
            self._box = MultiFernet([Fernet(key) for key in keys])
        except ValueError as exc:
            raise ValueError("SAHAY_CONNECTION_KEYS must hold Fernet keys, newest first, separated by commas") from exc

    @classmethod
    def from_settings(cls, settings: Settings) -> Vault:
        if settings.connection_keys:
            return cls([key.strip().encode() for key in settings.connection_keys.split(",") if key.strip()])
        # A laptop without a key. check_platform refuses to start any other live deployment without one.
        return cls([base64.urlsafe_b64encode(hashlib.sha256(f"connections|{settings.auth_secret}".encode()).digest())])

    def seal(self, org_id: str, connection_id: str, secret: str) -> str:
        return self._box.encrypt(json.dumps({"o": org_id, "c": connection_id, "s": secret}).encode()).decode()

    def open(self, org_id: str, connection_id: str, sealed: str) -> str:
        try:
            body = json.loads(self._box.decrypt(sealed.encode()))
        except (InvalidToken, ValueError) as exc:
            raise VaultError("the secret cannot be opened with the current keys") from exc
        if (body["o"], body["c"]) != (org_id, connection_id):
            raise VaultError("the secret belongs to another connection")
        return str(body["s"])

    def rotate(self, sealed: str) -> str:
        """The same secret under the newest key."""
        try:
            return self._box.rotate(sealed.encode()).decode()
        except InvalidToken as exc:
            raise VaultError("the secret cannot be opened with the current keys") from exc
