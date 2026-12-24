"""Reads one patient's records from a client's FHIR R4 server. It never writes there.

Sign-in is SMART Backend Services: a token request signed with the client's private key, for read access only.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from ..health import fhir_rows
from .outbound import Answer, Outbound, OutboundError, check_url
from .store import Connection

RESOURCES = ("Patient", "MedicationRequest", "Medication", "Observation", "Appointment")
MAX_PAGES = 5
PAGE = 100
ASSERTION_S = 240  # SMART allows five minutes at most
TOKEN_MARGIN_S = 30
MAX_TOKENS = 512
RECORD_REF = re.compile(r"[A-Za-z0-9.\-]{1,64}")  # the FHIR id type
_tokens: OrderedDict[tuple[str, int], tuple[str, float]] = OrderedDict()
_lock = threading.Lock()


@dataclass(frozen=True)
class Found:
    resources: list[dict[str, Any]]
    complete: bool
    read_at: str


def india_now() -> str:
    """The same form as the record's own times, so an answer can repeat it as it is."""
    return datetime.now(fhir_rows.INDIA).strftime("%Y-%m-%d %H:%M")


def algorithm(pem: str) -> str:
    """The signature for this private key. SMART servers accept RS384 and ES384."""
    try:
        key = load_pem_private_key(pem.encode(), password=None)
    except (ValueError, TypeError) as exc:
        raise ValueError("not a private key") from exc
    if isinstance(key, rsa.RSAPrivateKey) and key.key_size >= 2048:
        return "RS384"
    if isinstance(key, ec.EllipticCurvePrivateKey) and isinstance(key.curve, ec.SECP384R1):
        return "ES384"
    raise ValueError("this kind of key cannot sign")


def system_id(conn: Connection) -> str:
    """Names the record system, not the key: a new key for the same server keeps the confirmed patients."""
    return conn.config["base_url"]


class FhirServer:
    def __init__(self, conn: Connection, secret: str, out: Outbound, deadline: float) -> None:
        self.conn, self._secret, self._out, self._deadline = conn, secret, out, deadline
        self.base = check_url(conn.config["base_url"])

    def _token(self) -> str:
        with _lock:
            held = _tokens.get(self.conn.key)
        if held and held[1] > time.time() + TOKEN_MARGIN_S:
            return held[0]
        now, url, client = int(time.time()), self.conn.config["token_url"], self.conn.config["client_id"]
        assertion = jwt.encode({"iss": client, "sub": client, "aud": url, "jti": uuid.uuid4().hex, "iat": now, "exp": now + ASSERTION_S},
                               self._secret, algorithm=algorithm(self._secret), headers={"kid": self.conn.config["key_id"]})
        suffix = "read" if self.conn.config.get("scopes") == "v1" else "rs"
        reply = self._out.request("POST", url, key=self.conn.key, deadline=self._deadline, form={
            "grant_type": "client_credentials", "scope": " ".join(f"system/{r}.{suffix}" for r in RESOURCES),
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer", "client_assertion": assertion}).body
        token = reply.get("access_token") if isinstance(reply, dict) else None
        life = reply.get("expires_in", 0) if isinstance(reply, dict) else 0
        if not isinstance(token, str) or not token.isascii() or not token.isprintable() or not isinstance(life, int | float):
            raise OutboundError("answer")
        with _lock:
            _tokens[self.conn.key] = (token, time.time() + min(life, 3600))
            while len(_tokens) > MAX_TOKENS:
                _tokens.popitem(last=False)
        return token

    def _get(self, url: str, params: dict[str, str] | None = None) -> Answer:
        try:
            return self._out.request("GET", url, key=self.conn.key, deadline=self._deadline, params=params,
                                     headers={"Authorization": f"Bearer {self._token()}", "Accept": "application/fhir+json"})
        except OutboundError as exc:
            if exc.kind == "auth":
                with _lock:
                    _tokens.pop(self.conn.key, None)  # the next call signs in again
            raise

    def _next(self, bundle: dict[str, Any]) -> tuple[str, dict[str, str]] | None:
        """The next page, only on the same server and path: the token must not travel anywhere else."""
        link = next((x.get("url") for x in bundle.get("link") or [] if isinstance(x, dict) and x.get("relation") == "next"), None)
        if not link:
            return None
        parts, base = urlsplit(str(link)), urlsplit(self.base)
        same = (parts.scheme, parts.hostname, parts.port or 443) == (base.scheme, base.hostname, base.port or 443)
        if not same or not (parts.path + "/").startswith(base.path + "/") or ".." in parts.path:
            raise OutboundError("answer")
        return f"{parts.scheme}://{parts.netloc}{parts.path}", dict(parse_qsl(parts.query, keep_blank_values=True))

    def _search(self, resource: str, params: dict[str, str]) -> Found:
        read_at, found = india_now(), []
        page: tuple[str, dict[str, str]] | None = (f"{self.base}/{resource}", params)
        for _ in range(MAX_PAGES):
            if page is None:
                break
            bundle = self._get(page[0], page[1]).body
            if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle":
                raise OutboundError("answer")
            found += [e["resource"] for e in bundle.get("entry") or [] if isinstance(e, dict) and isinstance(e.get("resource"), dict)]
            page = self._next(bundle)
        # A server says "I left something out" with an OperationOutcome inside the results.
        left_out = any(r.get("resourceType") == "OperationOutcome" for r in found)
        return Found(found, page is None and not left_out, read_at)

    def _mine(self, found: Found, kind: str, ref: str) -> Found:
        mine = [r for r in found.resources if r.get("resourceType") == "Medication"
                or (r.get("resourceType") == kind and fhir_rows.belongs_to(r, ref, self.base))]
        strange = any(r.get("resourceType") == kind and not fhir_rows.belongs_to(r, ref, self.base) for r in found.resources)
        return Found(mine, found.complete and not strange, found.read_at)

    def medicines(self, ref: str) -> Found:
        return self._mine(self._search("MedicationRequest", {
            "patient": ref, "_include": "MedicationRequest:medication", "_count": str(PAGE)}), "MedicationRequest", ref)

    def labs(self, ref: str) -> Found:
        return self._mine(self._search("Observation", {"patient": ref, "category": "laboratory", "_sort": "-date", "_count": str(PAGE)}),
                          "Observation", ref)

    def appointments(self, ref: str) -> Found:
        return self._mine(self._search("Appointment", {"patient": ref, "date": f"ge{date.today().isoformat()}", "_count": str(PAGE)}),
                          "Appointment", ref)

    def patient(self, ref: str) -> dict[str, Any]:
        """One patient by the record id that a staff member confirmed."""
        if not RECORD_REF.fullmatch(ref):
            raise OutboundError("missing")
        found = self._get(f"{self.base}/Patient/{ref}").body
        if not isinstance(found, dict) or found.get("resourceType") != "Patient" or found.get("id") != ref:
            raise OutboundError("answer")
        return fhir_rows.person(found)

    def by_number(self, number: str) -> list[dict[str, Any]]:
        """Patients with exactly this hospital number. There is no search by name."""
        found = self._search("Patient", {"identifier": number, "_count": "5"})
        people = [fhir_rows.person(r) for r in found.resources if r.get("resourceType") == "Patient"]
        return [p for p in people if RECORD_REF.fullmatch(p["record_ref"]) and number.rsplit("|", 1)[-1] in p["numbers"]][:5]

    def check(self) -> bool:
        """For the Test button: signs in and reads the server's own description. No patient is read."""
        body = self._get(f"{self.base}/metadata", {}).body
        return isinstance(body, dict) and body.get("resourceType") == "CapabilityStatement" and str(body.get("fhirVersion", "")).startswith("4.")
