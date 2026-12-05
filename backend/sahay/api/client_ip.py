"""The caller's address, and the per-address limit on routes that need no sign-in.

``X-Forwarded-For`` is only believed when the direct peer is inside a configured proxy
range; otherwise anyone could invent a new address for every request. The header is read from
the right: the first entry that is not one of our proxies is the client.
"""

from __future__ import annotations

import ipaddress
from functools import lru_cache

from fastapi import HTTPException, Request

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


@lru_cache(maxsize=16)
def proxy_networks(spec: str) -> tuple[Network, ...]:
    """Parse the comma-separated CIDR list. A bad entry fails startup, not a request."""
    return tuple(ipaddress.ip_network(part.strip(), strict=False) for part in spec.split(",") if part.strip())


def _address(text: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        parsed = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    mapped = getattr(parsed, "ipv4_mapped", None)
    return mapped or parsed


def resolve_client_ip(peer: str | None, forwarded_for: str | None, trusted: tuple[Network, ...]) -> str:
    current = _address(peer or "")
    if current is None:
        return peer or "unknown"
    if forwarded_for:
        hops = forwarded_for.split(",")
        while hops and any(current in network for network in trusted):
            previous = _address(hops.pop())
            if previous is None:
                break
            current = previous
    return str(current)


def client_ip(req: Request) -> str:
    trusted = proxy_networks(req.app.state.settings.trusted_proxy_cidrs)
    return resolve_client_ip(req.client.host if req.client else None, req.headers.get("x-forwarded-for"), trusted)


async def _limit(req: Request, limiter: str) -> None:
    allowed, retry = await getattr(req.app.state, limiter).acquire(client_ip(req))
    if not allowed:
        raise HTTPException(429, "Too many requests. Please wait a moment.",
                            headers={"Retry-After": str(int(retry) + 1)})


async def public_rate_limit(req: Request) -> None:
    """Dependency for unauthenticated routes."""
    await _limit(req, "ip_limiter")


async def webhook_rate_limit(req: Request) -> None:
    """The provider webhook has its own, larger allowance."""
    await _limit(req, "webhook_limiter")
