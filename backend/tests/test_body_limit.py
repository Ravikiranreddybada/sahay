from __future__ import annotations

from sahay.main import RequestSizeLimitMiddleware


async def _run(body_chunks, headers=(), limit=5):
    received = 0
    output = []

    async def receive():
        nonlocal received
        received += 1
        return body_chunks.pop(0) if body_chunks else {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        output.append(message)

    async def app(scope, recv, send_msg):
        body = bytearray()
        while True:
            event = await recv()
            if event["type"] != "http.request":
                break
            body.extend(event.get("body", b""))
            if not event.get("more_body", False):
                break
        await send_msg({"type": "http.response.start", "status": 200, "headers": []})
        await send_msg({"type": "http.response.body", "body": bytes(body)})

    middleware = RequestSizeLimitMiddleware(app, limit=limit)
    scope = {"type": "http", "method": "POST", "headers": list(headers), "app": type("App", (), {"state": type("State", (), {})()})()}
    await middleware(scope, receive, send)
    return output, received


async def test_s11_oversize_content_length_rejected_without_reading():
    output, received = await _run([], [(b"content-length", b"6")])
    assert output[0]["status"] == 413
    assert received == 0


async def test_s11_chunked_body_over_limit_rejected():
    output, _ = await _run([
        {"type": "http.request", "body": b"123", "more_body": True},
        {"type": "http.request", "body": b"456", "more_body": False},
    ])
    assert output[0]["status"] == 413


async def test_s11_normal_body_passes():
    output, _ = await _run([{"type": "http.request", "body": b"12345", "more_body": False}])
    assert output[0]["status"] == 200
