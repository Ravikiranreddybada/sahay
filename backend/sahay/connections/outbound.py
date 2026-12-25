"""The only way out to an address that a client typed.

A client can type any address, so each request is checked: HTTPS only, a public address only, and the
connection goes to the exact address that was checked. A name that later points somewhere else therefore
cannot move the request. No redirect is followed, no proxy setting is read, and size and time are limited.

There is no setting that allows a private network. A test gives its own resolver and transport.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import socket
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from ..obs.metrics import OUTSIDE_ERRORS
from ..reliability.breaker import CircuitBreaker

log = logging.getLogger("sahay.connections")
logging.getLogger("httpx").setLevel(logging.WARNING)  # it writes each address, and an address can hold a patient number
PORTS = frozenset({443, 8443, 9443})
MAX_BYTES = 4_000_000
GOOD = frozenset({200, 201})
ACCEPTED = frozenset(range(200, 300))
CONNECT_S = 3.0
MIN_TIME_S = 0.05
MAX_BREAKERS = 1024
# Ranges that carry another address inside. The inner address may be private, so they are refused.
_CARRIERS = tuple(ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32", "::/96"))

Resolver = Callable[[str, int], Iterable[str]]


class OutboundError(Exception):
    """`kind` is one of: address, auth, missing, refused, limit, unavailable, answer. It never holds what the service sent."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


@dataclass(frozen=True)
class Answer:
    body: Any
    headers: Mapping[str, str]


def _dns(host: str, port: int) -> list[str]:
    return [str(info[4][0]) for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def is_public(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return is_public(str(ip.ipv4_mapped))
        if any(ip in net for net in _CARRIERS):
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def check_url(url: str) -> str:
    """The same address without a last slash. Used when an owner saves it, and again before each request."""
    url = url.strip()
    try:
        parts = urlsplit(url)
        port = parts.port or 443
    except ValueError:
        raise OutboundError("address") from None
    plain = url.isascii() and url.isprintable() and "\\" not in url and " " not in url
    if (parts.scheme != "https" or not parts.hostname or not plain or parts.username is not None or parts.password is not None
            or parts.query or parts.fragment or port not in PORTS or ".." in parts.path):
        raise OutboundError("address")
    return url.rstrip("/")


class Outbound:
    def __init__(self, resolver: Resolver = _dns, transport: httpx.BaseTransport | None = None) -> None:
        self._resolver = resolver
        # A connection is not used twice. The pool knows it by address only, and two names can share one address.
        self._client = httpx.Client(trust_env=False, follow_redirects=False, transport=transport,
                                    limits=httpx.Limits(max_connections=100, max_keepalive_connections=0))
        self._breakers: OrderedDict[tuple[str, int], CircuitBreaker] = OrderedDict()
        self._lock = threading.Lock()

    def close(self) -> None:
        self._client.close()

    def _breaker(self, key: tuple[str, int]) -> CircuitBreaker:
        with self._lock:
            breaker = self._breakers.pop(key, None) or CircuitBreaker(f"connection:{key[0]}", failure_threshold=3)
            self._breakers[key] = breaker
            while len(self._breakers) > MAX_BREAKERS:
                self._breakers.popitem(last=False)
            return breaker

    def _pin(self, host: str, port: int) -> str:
        """One address for the host. Every address it has must be public, or none is used."""
        try:
            found = list(self._resolver(host, port))
        except (OSError, UnicodeError):
            raise OutboundError("unavailable") from None
        if not found or not all(is_public(a) for a in found):
            raise OutboundError("address")
        return sorted(found, key=lambda a: ":" in a)[0]  # IPv4 first: many hosts have no IPv6 route

    def post(self, url: str, body: bytes, *, key: tuple[str, int], deadline: float, headers: Mapping[str, str]) -> None:
        """Send a finished body. Every 2xx is a yes, and the answer itself is not read."""
        self._guarded(key, lambda: self._send("POST", url, deadline, None, headers, None, ACCEPTED, body))

    def request(self, method: str, url: str, *, key: tuple[str, int], deadline: float, params: Mapping[str, str] | None = None,
                headers: Mapping[str, str] | None = None, form: Mapping[str, str] | None = None,
                statuses: frozenset[int] = GOOD) -> Answer:
        """`key` names the connection: a dead service stops only its own client. `deadline` is a time.monotonic() value."""
        return self._guarded(key, lambda: self._send(method, url, deadline, params, headers, form, statuses))

    def _guarded(self, key: tuple[str, int], send: Callable[[], Answer]) -> Answer:
        breaker = self._breaker(key)
        if not breaker.allow():
            raise OutboundError("unavailable")
        try:
            answer = send()
        except OutboundError as exc:
            OUTSIDE_ERRORS.labels(kind=exc.kind).inc()
            if exc.kind == "unavailable":
                breaker.record_failure()
            else:
                breaker.record_success()  # the service answered, or it was never asked
            raise
        except BaseException:
            breaker.release_probe()
            raise
        breaker.record_success()
        return answer

    def _send(self, method: str, url: str, deadline: float, params: Mapping[str, str] | None, headers: Mapping[str, str] | None,
              form: Mapping[str, str] | None, statuses: frozenset[int], content: bytes | None = None) -> Answer:
        parts = urlsplit(check_url(url))
        host, port = parts.hostname or "", parts.port or 443
        address = self._pin(host, port)
        left = deadline - time.monotonic()
        if left <= MIN_TIME_S:
            raise OutboundError("unavailable")
        target = httpx.URL(scheme="https", host=address, port=port, path=parts.path or "/", params=dict(params) if params else None)
        request = self._client.build_request(
            method, target, data=dict(form) if form else None, content=content, timeout=httpx.Timeout(left, connect=min(CONNECT_S, left)),
            headers={"Accept": "application/json", **(headers or {}), "Accept-Encoding": "identity",
                     "Host": host if port == 443 else f"{host}:{port}"},
            extensions={"sni_hostname": host})  # the certificate is checked against the name, not the address
        try:
            response = self._client.send(request, stream=True)
            try:
                return self._read(response, deadline, statuses, wanted=content is None)
            finally:
                response.close()
        except httpx.HTTPError as exc:
            log.warning("outbound request failed: %s", type(exc).__name__)
            raise OutboundError("unavailable") from None

    @staticmethod
    def _read(response: httpx.Response, deadline: float, statuses: frozenset[int], *, wanted: bool = True) -> Answer:
        status = response.status_code
        if status in statuses:
            return Outbound._body(response, deadline) if wanted else Answer(None, {})
        if status in {401, 403}:
            raise OutboundError("auth")
        if status in {404, 410}:
            raise OutboundError("missing")
        if status == 429:
            raise OutboundError("limit")
        if status >= 500:
            raise OutboundError("unavailable")
        raise OutboundError("refused")  # a redirect ends here too

    @staticmethod
    def _body(response: httpx.Response, deadline: float) -> Answer:
        data = bytearray()
        for chunk in response.iter_bytes(65_536):
            data += chunk
            if len(data) > MAX_BYTES:
                raise OutboundError("answer")
            if time.monotonic() > deadline:
                raise OutboundError("unavailable")
        try:
            return Answer(json.loads(bytes(data)), response.headers)
        except (ValueError, RecursionError):
            raise OutboundError("answer") from None


_outbound: Outbound | None = None


def outbound() -> Outbound:
    global _outbound
    if _outbound is None:
        _outbound = Outbound()
    return _outbound


def set_outbound(new: Outbound | None) -> None:
    global _outbound
    _outbound = new
