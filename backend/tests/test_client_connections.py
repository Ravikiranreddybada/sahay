"""Each live client uses its own provider and key. The key cannot be read back, moved or leaked."""

import asyncio
import json
import threading
from pathlib import Path

import httpx
import httpx2
import pytest
from cryptography.fernet import Fernet

from sahay.connections import rotate, store
from sahay.connections.ai import Http, adapter
from sahay.connections.catalog import PROVIDERS
from sahay.connections.vault import Vault, VaultError
from sahay.llm.base import LLMError
from sahay.llm.pricing import model_config
from sahay.store.tenant import org_scope
from sahay.tenancy import people
from tests.test_live_people import add, new_client, sign_in
from tests.test_live_people import client as client  # noqa: F401 - fixture

GOOD_G, GOOD_A, BAD = "AIza-good-key-of-client-one-1111", "sk-ant-good-key-of-client-two-2222", "AIza-wrong-key-999999999"


def _args(schema):
    """A valid answer for any schema the agent asks for."""
    out = {}
    for name, spec in schema.get("properties", {}).items():
        if name in schema.get("required", []):
            kind = spec.get("type")
            out[name] = (spec["enum"][0] if "enum" in spec else 0.9 if kind == "number" else False if kind == "boolean"
                         else [] if kind == "array" else {} if kind == "object" else "ready")
    return {**out, **({"intent": "chitchat", "confidence": 0.95} if "intent" in out else {})}


class Providers:
    """Google and Anthropic, as far as this test needs them. Records which key asked."""

    def __init__(self):
        self.seen = []
        self.down = set()
        self.lock = threading.Lock()

    def gemini(self, request):
        key = request.headers["x-goog-api-key"]
        with self.lock:
            self.seen.append(("gemini", key))
        if key in self.down:
            return httpx.Response(503, text="overloaded")
        if key != GOOD_G:
            return httpx.Response(400, json={"error": {"message": f"API key not valid: {key}", "details": [{"reason": "API_KEY_INVALID"}]}})
        tool = json.loads(request.content)["tools"][0]["functionDeclarations"][0]
        call = {"name": tool["name"], "args": _args(tool["parametersJsonSchema"])}
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"functionCall": call}]}}],
                                         "usageMetadata": {"promptTokenCount": 100, "candidatesTokenCount": 10}})

    def anthropic(self, request):
        key = request.headers["authorization"].removeprefix("Bearer ")
        with self.lock:
            self.seen.append(("anthropic", key))
        body = json.loads(request.content)
        if key != GOOD_A:
            return httpx2.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": f"bad {key}"}})
        if body.get("tool_choice", {}).get("type") == "tool" and body["model"] != "claude-haiku-5-5":
            return httpx2.Response(400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "not supported"}})
        tool = body["tools"][0]
        return httpx2.Response(200, json={
            "id": "m", "type": "message", "role": "assistant", "model": body["model"], "stop_reason": "tool_use", "stop_sequence": None,
            "content": [{"type": "tool_use", "id": "t1", "name": tool["name"], "input": _args(tool["input_schema"])}],
            "usage": {"input_tokens": 50, "output_tokens": 5}})


@pytest.fixture
def providers(client):  # noqa: F811
    fake = Providers()
    clients = client.app.state.agent.deps.clients
    before = clients.http
    clients.http = Http(httpx.AsyncClient(transport=httpx.MockTransport(fake.gemini)),
                        httpx2.AsyncClient(transport=httpx2.MockTransport(fake.anthropic)))
    clients._routers.clear()
    yield fake
    clients.http = before


def connect(client, owner, provider, secret, on=True, **config):  # noqa: F811
    r = client.post("/v1/org/connections", headers=owner, json={"provider": provider, "secret": secret, "config": config})
    assert r.status_code == 201, r.text
    assert secret not in r.text
    if on:
        assert client.post(f"/v1/org/connections/{r.json()['id']}/on", headers=owner).status_code == 200
    return r.json()


def patient_of(client, org_id, email, patient_id=None):  # noqa: F811
    sql = client.app.state.agent.deps.sql

    async def invite():
        with org_scope(org_id):
            return await people.invite(sql, org_id=org_id, actor="t", email=email, name="Pat Ient", role="patient", patient_id=patient_id, ttl_s=600)

    made = client.portal.call(invite)
    headers = sign_in(client, email)
    assert client.post("/v1/join", headers=headers, json={"token": made["token"]}).status_code == 200
    return headers


def say(client, headers, text, thread="t"):  # noqa: F811
    r = client.post("/v1/chat", headers=headers, json={"message": text, "thread_id": thread})
    assert r.status_code == 200, r.text
    return r.json()


def test_two_clients_use_two_providers_at_the_same_time(client, providers):  # noqa: F811
    one, owner1 = new_client(client, "One Hospital", "o@one.test")
    two, owner2 = new_client(client, "Two Hospital", "o@two.test")
    connect(client, owner1, "gemini", GOOD_G)
    connect(client, owner2, "anthropic", GOOD_A, smart="claude-sonnet-5-6")
    first, second = patient_of(client, one, "p@one.test"), patient_of(client, two, "p@two.test")
    providers.seen.clear()
    answers = {}
    threads = [threading.Thread(target=lambda h=h, k=k: answers.update({k: say(client, h, "Can you tell me something nice about you")}))
               for k, h in (("one", first), ("two", second))]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert (answers["one"]["mode"], answers["two"]["mode"]) == ("gemini", "anthropic")
    assert set(providers.seen) == {("gemini", GOOD_G), ("anthropic", GOOD_A)}


def test_a_client_without_a_connection_never_uses_our_key(client, providers):  # noqa: F811
    org_id, _ = new_client(client, "Bare Hospital", "o@bare.test")
    router = client.app.state.agent.deps.router

    class Ours:
        name = "gemini"

        async def generate(self, **_):
            raise AssertionError("the platform's own key was used for a client")

    before, router.provider = router.provider, Ours()
    try:
        assert say(client, patient_of(client, org_id, "p@bare.test"), "hello there my friend")["mode"] == "offline"
    finally:
        router.provider = before
    assert providers.seen == []


def test_a_wrong_key_is_explained_and_cannot_be_switched_on(client, providers):  # noqa: F811
    _, owner = new_client(client, "Wrong Hospital", "o@wrong.test")
    made = connect(client, owner, "gemini", BAD, on=False)
    assert made["test_status"] == "failed" and "refused this key" in made["test_detail"] and BAD not in json.dumps(made)
    assert client.post(f"/v1/org/connections/{made['id']}/on", headers=owner).status_code == 409


def test_a_key_that_stops_working_gives_a_safe_answer_and_a_visible_status(client, providers):  # noqa: F811
    org_id, owner = new_client(client, "Stop Hospital", "o@stop.test")
    connect(client, owner, "gemini", GOOD_G)
    patient = patient_of(client, org_id, "p@stop.test")
    clients = client.app.state.agent.deps.clients
    row = client.portal.call(store.active, clients.sql, org_id, "ai")
    router = client.portal.call(clients._router, row)
    router.provider._api_key = BAD
    providers.seen.clear()
    result = say(client, patient, "Can you tell me something nice about you")
    assert result["status"] == "answered"
    assert len(providers.seen) == 1  # no retry, no second model
    assert all(b.state == "closed" and b._failures == 0 for b in router.breakers.values())
    shown = client.get("/v1/org/connections", headers=owner).json()["connections"][0]
    assert shown["test_status"] == "failed"
    assert shown["has_key"] is True and "sealed" not in shown


def test_an_outage_of_one_client_does_not_slow_another(client, providers):  # noqa: F811
    _, a = new_client(client, "Down Hospital", "o@down.test")
    _, b = new_client(client, "Up Hospital", "o@up.test")
    connect(client, a, "gemini", GOOD_G)
    connect(client, b, "gemini", GOOD_G)
    clients = client.app.state.agent.deps.clients

    async def run():
        rows = await clients.sql.fetch("domain", "SELECT org_id FROM live_orgs WHERE name IN ('Down Hospital','Up Hospital') ORDER BY name")
        down, up = [await clients._router(await store.active(clients.sql, r["org_id"], "ai")) for r in rows]
        for _ in range(10):
            down._breaker("gemini-3.5-flash-lite").record_failure()
        return down._breaker("gemini-3.5-flash-lite").state, up._breaker("gemini-3.5-flash-lite").state, up.degradation is down.degradation

    down, up, shared = client.portal.call(run)
    assert (down, up, shared) == ("open", "closed", False)


def test_the_key_is_not_in_the_database_the_traces_or_the_logs(client, providers, caplog, capfd):  # noqa: F811
    org_id, owner = new_client(client, "Quiet Hospital", "o@quiet.test")
    connect(client, owner, "gemini", GOOD_G)
    connect(client, owner, "gemini", BAD, on=False)
    say(client, patient_of(client, org_id, "p@quiet.test"), "Can you tell me something nice about you")
    client.post("/v1/org/connections", headers=owner, json={"provider": "gemini", "secret": GOOD_G, "config": "wrong shape"})
    too_long = client.post("/v1/org/connections", headers=owner, json={"provider": "gemini", "secret": GOOD_G * 400})
    assert too_long.status_code == 422 and GOOD_G not in too_long.text
    client.portal.call(client.app.state.agent.deps.sql.fetch, "domain", "SELECT 1", ())
    out = capfd.readouterr()
    assert GOOD_G not in caplog.text + out.out + out.err and BAD not in caplog.text + out.out + out.err
    folder = Path(client.app.state.settings.data_dir)
    for file in folder.rglob("*"):
        if file.is_file():
            data = file.read_bytes()
            assert GOOD_G.encode() not in data and BAD.encode() not in data, file.name


def test_only_an_owner_of_the_same_client_can_touch_a_connection(client, providers):  # noqa: F811
    _, a = new_client(client, "Own Hospital", "o@own.test")
    _, b = new_client(client, "Other Hospital", "o@other.test")
    made = connect(client, a, "gemini", GOOD_G)
    admin = add(client, a, "admin@own.test", "admin")
    assert client.delete(f"/v1/org/connections/{made['id']}", headers=admin).status_code == 403
    assert client.delete(f"/v1/org/connections/{made['id']}", headers=b).status_code == 404
    for step in ("test", "on", "off"):
        assert client.post(f"/v1/org/connections/{made['id']}/{step}", headers=b).status_code == 404
    assert client.get("/v1/org/connections", headers=b).json()["connections"] == []


def test_an_old_sign_in_cannot_change_a_connection(client, monkeypatch):  # noqa: F811
    _, owner = new_client(client, "Old Hospital", "o@old.test")
    monkeypatch.setattr(client.app.state.settings, "reauth_max_age_s", -1)
    r = client.post("/v1/org/connections", headers=owner, json={"provider": "gemini", "secret": GOOD_G})
    assert r.status_code == 403 and r.headers["X-Reauth-Required"] == "1"


def test_a_sealed_key_does_not_open_in_another_row_or_with_another_vault():
    vault = Vault([Fernet.generate_key()])
    sealed = vault.seal("c-a", "CN-1", "secret-value")
    assert vault.open("c-a", "CN-1", sealed) == "secret-value"
    for org, conn in (("c-b", "CN-1"), ("c-a", "CN-2")):
        with pytest.raises(VaultError):
            vault.open(org, conn, sealed)
    with pytest.raises(VaultError):
        Vault([Fernet.generate_key()]).open("c-a", "CN-1", sealed)


def test_keys_can_be_rotated_without_adding_them_again(client, providers):  # noqa: F811
    org_id, owner = new_client(client, "Turn Hospital", "o@turn.test")
    made = connect(client, owner, "gemini", GOOD_G)
    clients = client.app.state.agent.deps.clients
    old_key, new_key = Fernet.generate_key(), Fernet.generate_key()
    sealed = Vault([old_key]).seal(org_id, made["id"], GOOD_G)

    async def run():
        kept = await clients.sql.fetch("domain", "SELECT connection_id, secret FROM org_connections")
        await clients.sql.execute("domain", "UPDATE org_connections SET secret='' WHERE connection_id<>?", (made["id"],))
        await clients.sql.execute("domain", "UPDATE org_connections SET secret=? WHERE connection_id=?", (sealed, made["id"]))
        moved = await rotate.rotate_all(clients.sql, Vault([new_key, old_key]))
        row = await store.by_id(clients.sql, org_id, made["id"])
        for r in kept:
            await clients.sql.execute("domain", "UPDATE org_connections SET secret=? WHERE connection_id=?", (r["secret"], r["connection_id"]))
        return moved, Vault([new_key]).open(org_id, made["id"], row.sealed)

    assert client.portal.call(run) == (1, GOOD_G)


def test_a_change_of_settings_or_connection_gives_a_new_cache_name(client, providers):  # noqa: F811
    from sahay.agent.graph import cache_tenant
    from sahay.tenancy.settings import turn_context

    org_id, owner = new_client(client, "Cache Hospital", "o@cache.test")
    sql = client.app.state.agent.deps.sql
    names = [cache_tenant(client.portal.call(turn_context, sql, "x", org_id))]
    client.post("/v1/org/settings", headers=owner, json={"accent": "blue"})
    names.append(cache_tenant(client.portal.call(turn_context, sql, "x", org_id)))
    connect(client, owner, "gemini", GOOD_G)
    names.append(cache_tenant(client.portal.call(turn_context, sql, "x", org_id)))
    assert len(set(names)) == 3 and all(n.startswith(org_id + ":") for n in names)
    assert cache_tenant(None) == "default" and cache_tenant({"id": "sunrise"}) == "sunrise"


def test_our_environment_does_not_travel_with_a_client_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "platform-token")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "platform-key")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://elsewhere.test")
    seen = {}

    def reply(request):
        seen.update(url=str(request.url), headers=str(dict(request.headers)))
        return httpx2.Response(401, json={"type": "error", "error": {"type": "authentication_error", "message": "no"}})

    llm = adapter("anthropic", GOOD_A, Http(anthropic=httpx2.AsyncClient(transport=httpx2.MockTransport(reply))))
    with pytest.raises(LLMError) as error:
        asyncio.run(llm.generate(model="claude-haiku-5-5", system="s", messages=[{"role": "user", "content": "x"}]))
    assert error.value.kind == "auth"
    assert seen["url"].startswith("https://api.anthropic.com/") and "platform-" not in seen["headers"]


def test_every_offered_model_has_its_own_price():
    prices = model_config()["models"]
    assert all(model in prices for p in PROVIDERS.values() for model in p.models)


def test_a_model_that_refuses_forced_tools_is_asked_in_words():
    fake = Providers()
    llm = adapter("anthropic", GOOD_A, Http(anthropic=httpx2.AsyncClient(transport=httpx2.MockTransport(fake.anthropic))))
    from sahay.llm.base import ToolSpec
    tool = ToolSpec("emit_x", "d", {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]})
    for model in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-sonnet-5-6", "claude-opus-5-6"):
        out = asyncio.run(llm.generate(model=model, system="s", messages=[{"role": "user", "content": "x"}], tools=[tool],
                                       tool_choice={"type": "tool", "name": "emit_x"}))
        assert out.tool_calls[0].name == "emit_x"


def test_usage_is_counted_per_client_and_a_full_day_stops_the_model(client, providers):  # noqa: F811
    org_id, owner = new_client(client, "Count Hospital", "o@count.test")
    sql = client.app.state.agent.deps.sql
    client.portal.call(sql.execute, "domain", "UPDATE live_orgs SET limits=? WHERE org_id=?", (json.dumps({"daily_tokens": 10}), org_id))
    connect(client, owner, "gemini", GOOD_G)
    patient = patient_of(client, org_id, "p@count.test")
    providers.seen.clear()
    say(client, patient, "Can you tell me something nice about you")
    assert providers.seen == []  # the day's limit is smaller than one call
