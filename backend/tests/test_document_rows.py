"""Photo to record: the person checks the rows, and only then are they saved and checked."""

import sahay.api.records_routes as handlers
from sahay.health.extract import Extraction
from sahay.llm.router import _content_chars
from sahay.llm.vllm_adapter import _openai_messages
from tests.test_phase_e_access import client as client  # noqa: F401  (the demo-mode app fixture)
from tests.test_phase_e_access import login

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
FOUND = Extraction(kind="prescription", medicines=[
    {"name": "Tab Combiflam", "frequency": "1 tablet at night"}, {"name": "2. Tab. Dolo 650", "strength": "650 mg"}],
    results=[{"test": "HbA1c", "value": 7.1, "unit": "%"}, {"test": "Haemoglobin", "value": 13, "unit": "g/dL"}])


def test_names_lose_the_form_prefix_and_both_lists_are_required():
    assert [m.name for m in FOUND.medicines] == ["Combiflam", "Dolo 650"]
    assert {"medicines", "results"} <= set(Extraction.model_json_schema()["required"])


def test_a_picture_is_sent_as_an_image_part_and_not_counted_by_its_bytes():
    message = {"role": "user", "content": [{"type": "image", "media_type": "image/png", "data": "A" * 400_000},
                                           {"type": "text", "text": "read"}]}
    [sent] = _openai_messages([message])
    assert sent["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert _content_chars(message["content"]) < 10_000


def test_rows_are_saved_only_on_confirm_and_then_checked(client, monkeypatch):
    async def fake(router, **kw):
        return FOUND

    monkeypatch.setattr(handlers, "can_read_photos", lambda router: True)
    monkeypatch.setattr(handlers, "extract", fake)
    _, h = login(client, "U1001")
    names = lambda: [m["name"] for m in client.get("/v1/health/overview", headers=h).json()["medications"]["medications"]]  # noqa: E731
    draft = client.post("/v1/health/documents/draft", headers=h, files={"file": ("rx.png", PNG, "image/png")}).json()
    assert draft["rows"]["medicines"][0]["name"] == "Combiflam" and "Combiflam" not in names()

    body = {"document_id": draft["id"], **{k: draft["rows"][k] for k in ("medicines", "results")}}
    for _ in range(2):  # saving the same document again replaces it
        saved = client.post("/v1/health/documents/confirm", headers=h, json=body).json()
    assert saved["medicines_saved"] == 2 and saved["results_saved"] == 1 and saved["results_not_charted"] == ["Haemoglobin"]
    assert names().count("Combiflam") == 1
    assert any(d["molecule"] == "paracetamol" for d in saved["safety"]["duplicates"])


def test_two_people_can_save_the_very_same_file(client, monkeypatch):
    async def fake(router, **kw):
        return FOUND

    monkeypatch.setattr(handlers, "can_read_photos", lambda router: True)
    monkeypatch.setattr(handlers, "extract", fake)
    for _ in range(2):  # two visitors, one document
        client.cookies.clear()
        _, h = login(client, "U1001")
        draft = client.post("/v1/health/documents/draft", headers=h, files={"file": ("rx.png", PNG, "image/png")}).json()
        body = {"document_id": draft["id"], "medicines": draft["rows"]["medicines"], "results": []}
        assert client.post("/v1/health/documents/confirm", headers=h, json=body).status_code == 200


def test_a_file_that_is_not_a_picture_never_reaches_the_model(client, monkeypatch):
    async def never(router, **kw):
        raise AssertionError("the model was called")

    monkeypatch.setattr(handlers, "can_read_photos", lambda router: True)
    monkeypatch.setattr(handlers, "extract", never)
    _, h = login(client, "U1001")
    r = client.post("/v1/health/documents/draft", headers=h, files={"file": ("x.png", b"not a png", "image/png")})
    assert r.status_code == 400


async def test_a_picture_reaches_gemini_as_json_and_claude_as_a_base64_source(monkeypatch):
    import base64
    import json

    import httpx

    from sahay.llm.anthropic_llm import _native
    from sahay.llm.gemini_llm import GeminiLLM

    data = base64.b64encode(PNG).decode()
    message = {"role": "user", "content": [{"type": "image", "media_type": "image/png", "data": data},
                                           {"type": "text", "text": "read"}]}
    sent = {}

    def reply(request):
        sent.update(json.loads(request.content))
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "ok"}]}}]})

    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    llm = GeminiLLM(client=httpx.AsyncClient(transport=httpx.MockTransport(reply)))
    await llm.generate(model="m", system="s", messages=[message])
    assert sent["contents"][0]["parts"][0] == {"inlineData": {"mimeType": "image/png", "data": data}}
    assert _native(message)["content"][0]["source"] == {"type": "base64", "media_type": "image/png", "data": data}
