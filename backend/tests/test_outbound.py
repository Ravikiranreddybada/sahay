"""A client can type any address. Sahay must not be used to reach a private network."""

import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from sahay.connections.outbound import MAX_BYTES, Outbound, OutboundError, check_url, is_public

PUBLIC = "93.184.216.34"
KEY = ("CN-1", 1)


def out(handler, addresses=(PUBLIC,)):
    return Outbound(lambda host, port: addresses, httpx.MockTransport(handler))


def ask(o, url="https://records.test/r4", key=KEY, seconds=5.0):
    return o.request("GET", url, key=key, deadline=time.monotonic() + seconds)


def kind(o, **kw):
    with pytest.raises(OutboundError) as error:
        ask(o, **kw)
    return error.value.kind


@pytest.mark.parametrize("address", ["127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1",
                                     "::1", "fe80::1", "fd00::1", "::ffff:10.0.0.1", "::ffff:169.254.169.254", "64:ff9b::a00:1", "2002:a00:1::",
                                     "::10.0.0.1", "not-an-address"])
def test_a_private_address_is_never_public(address):
    assert not is_public(address)
    asked = []
    assert kind(out(lambda r: asked.append(r) or httpx.Response(200, json={}), (PUBLIC, address))) == "address"
    assert asked == []  # one private address among public ones is enough to stop


@pytest.mark.parametrize("url", ["http://records.test", "ftp://records.test", "https://user:pw@records.test", "https://records.test:22/r4",
                                 "https://records.test/r4?x=1", "https://records.test/#a", "https://", "https://records.test/a/../b",
                                 "https://rec ords.test", "https://records.test\\@evil.test", "file:///etc/passwd", "https://récords.test"])
def test_only_a_plain_https_address_is_accepted(url):
    with pytest.raises(OutboundError):
        check_url(url)


def test_the_request_goes_to_the_address_that_was_checked():
    seen = []

    def handler(request):
        seen.append((request.url.host, request.headers["host"], request.extensions["sni_hostname"]))
        return httpx.Response(200, json={"ok": True})

    answers = iter([(PUBLIC,), ("127.0.0.1",)])  # the name changes to a private address after the check
    o = Outbound(lambda host, port: next(answers), httpx.MockTransport(handler))
    assert ask(o).body == {"ok": True}
    assert seen == [(PUBLIC, "records.test", "records.test")]
    assert kind(o) == "address"


def test_a_redirect_is_not_followed():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(302, headers={"location": "https://169.254.169.254/latest"})

    assert kind(out(handler)) == "refused"
    assert len(seen) == 1


def test_a_large_or_strange_answer_is_refused():
    assert kind(out(lambda r: httpx.Response(200, content=b"[" + b"1," * MAX_BYTES + b"1]"))) == "answer"
    assert kind(out(lambda r: httpx.Response(200, text="<html>"))) == "answer"


def test_a_dead_service_stops_only_its_own_client():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(503) if request.headers["host"] == "dead.test" else httpx.Response(200, json={})

    o = out(handler)
    for _ in range(3):
        assert kind(o, url="https://dead.test", key=("CN-dead", 1)) == "unavailable"
    before = len(calls)
    assert kind(o, url="https://dead.test", key=("CN-dead", 1)) == "unavailable"
    assert len(calls) == before  # the breaker is open, so the dead service is not asked
    assert ask(o, url="https://good.test", key=("CN-good", 1)).body == {}


def test_a_wrong_key_does_not_open_the_breaker():
    calls = []
    o = out(lambda r: calls.append(r) or httpx.Response(401))
    assert [kind(o) for _ in range(5)] == ["auth"] * 5
    assert len(calls) == 5


def test_the_certificate_must_belong_to_the_name(monkeypatch):
    """A real socket: a server without a valid certificate gets no request."""
    served = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            served.append(self.path)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr("sahay.connections.outbound.is_public", lambda _: True)
    monkeypatch.setattr("sahay.connections.outbound.PORTS", {server.server_port})
    try:
        assert kind(Outbound(lambda h, p: ("127.0.0.1",)), url=f"https://records.test:{server.server_port}/r4") == "unavailable"
    finally:
        server.shutdown()
        server.server_close()
    assert served == []


def test_the_log_never_holds_an_address(caplog):
    """A record system is asked with the patient's number in the address."""
    caplog.set_level(logging.DEBUG)
    ask(out(lambda r: httpx.Response(200, json={})), url="https://records.test/r4/Patient/MRN-77")
    kind(out(lambda r: httpx.Response(503)), url="https://records.test/r4/Patient/MRN-77")
    assert "MRN-77" not in caplog.text
