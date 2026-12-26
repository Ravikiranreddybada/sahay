"""Outside MCP clients: OAuth with PKCE, approval by the member, read-only tools, own records only."""

import base64
import hashlib
import secrets
import tempfile
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from sahay.config import get_settings
from tests.test_phase_e_access import login

BASE, REDIRECT = "http://127.0.0.1:8000", "http://localhost:9911/callback"


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("SAHAY_DATA_DIR", tempfile.mkdtemp(prefix="sahay-mcp-"))
    mp.setenv("SAHAY_REMINDER_INTERVAL_S", "0")
    mp.setenv("SAHAY_MCP_PUBLIC_URL", BASE)
    mp.setenv("SAHAY_RATE_LIMIT_PER_MIN", "1000")
    mp.setenv("SAHAY_IP_RATE_LIMIT_PER_MIN", "1000")
    get_settings.cache_clear()
    from sahay.main import create_app

    with TestClient(create_app(get_settings()), base_url=BASE) as c:
        yield c
    mp.undo()
    get_settings.cache_clear()


def register(client, scope=None):
    body = {"redirect_uris": [REDIRECT], "client_name": "Test outside app", "token_endpoint_auth_method": "none",
            **({"scope": scope} if scope else {})}
    response = client.post("/register", json=body)
    assert response.status_code == 201, response.text
    return response.json()["client_id"]


def start(client, client_id):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    response = client.get("/authorize", follow_redirects=False, params={
        "response_type": "code", "client_id": client_id, "redirect_uri": REDIRECT, "state": "xyz",
        "code_challenge": challenge, "code_challenge_method": "S256"})
    assert response.status_code == 302, response.text
    location = urlparse(response.headers["location"])
    assert location.path == "/connect"
    return parse_qs(location.query)["request"][0], verifier


def exchange(client, client_id, code, verifier):
    return client.post("/token", data={"grant_type": "authorization_code", "client_id": client_id, "code": code,
                                       "code_verifier": verifier, "redirect_uri": REDIRECT})


def connect(client, persona="U1001", scope=None):
    """The whole flow a real client and the member go through. Returns (tokens, member headers)."""
    client_id = register(client, scope)
    request_id, verifier = start(client, client_id)
    _, member = login(client, persona)
    accept = client.get("/v1/me/disclaimer", headers=member).json()
    client.post("/v1/me/disclaimer", headers=member, json={"version": accept["version"]})
    shown = client.get(f"/v1/me/connections/requests/{request_id}", headers=member).json()
    assert shown["client"] == "Test outside app" and shown["returns_to"] == "localhost" and shown["access"]
    url = client.post(f"/v1/me/connections/requests/{request_id}", headers=member, json={"approve": True}).json()["redirect_url"]
    query = parse_qs(urlparse(url).query)
    assert url.startswith(REDIRECT) and query["state"] == ["xyz"]
    response = exchange(client, client_id, query["code"][0], verifier)
    assert response.status_code == 200, response.text
    assert exchange(client, client_id, query["code"][0], verifier).status_code == 400  # one use only
    return {**response.json(), "client_id": client_id}, member


def rpc(client, token, method, params=None):
    return client.post("/mcp-gateway", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                       headers={"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"})


def call(client, token, name, arguments):
    return rpc(client, token, "tools/call", {"name": name, "arguments": arguments}).json()["result"]


def test_nothing_without_a_token_and_discovery_is_published(client):
    assert client.post("/mcp-gateway", json={}).status_code == 401
    meta = client.get("/.well-known/oauth-authorization-server").json()
    assert meta["code_challenge_methods_supported"] == ["S256"] and meta["registration_endpoint"] == f"{BASE}/register"
    assert client.get("/.well-known/oauth-protected-resource/mcp-gateway").json()["resource"] == f"{BASE}/mcp-gateway"


def test_only_read_tools_and_never_a_user_argument(client):
    tokens, _ = connect(client)
    tools = rpc(client, tokens["access_token"], "tools/list").json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert "get_order_status" in names and not names & {"cancel_order", "book_consultation", "set_vaccination_reminder", "revoke_care_access"}
    assert all("user_id" not in t["inputSchema"].get("properties", {}) for t in tools)
    refused = call(client, tokens["access_token"], "cancel_order", {"order_id": "ORD-1043"})
    assert refused["isError"]


def test_one_account_cannot_read_another(client):
    tokens, _ = connect(client, "U1001")
    mine = call(client, tokens["access_token"], "get_order_status", {"order_id": "ORD-1042"})
    assert not mine.get("isError") and mine["structuredContent"]["order_id"] == "ORD-1042"
    theirs = call(client, tokens["access_token"], "get_order_status", {"order_id": "ORD-2077", "user_id": "U1002"})
    assert theirs["isError"] and "prescription" not in str(theirs).lower()


def test_scopes_limit_the_tools(client):
    tokens, _ = connect(client, scope="claims:read")
    names = {t["name"] for t in rpc(client, tokens["access_token"], "tools/list").json()["result"]["tools"]}
    assert names == {"get_claim_status", "list_claims", "find_network_hospitals"}
    assert call(client, tokens["access_token"], "get_order_status", {"order_id": "ORD-1042"})["isError"]


def test_the_member_sees_the_connection_and_removing_it_ends_access(client):
    tokens, member = connect(client, "U1003")
    [row] = client.get("/v1/me/connections", headers=member).json()["connections"]
    assert row["client"] == "Test outside app" and "Insurance claims" in row["access"]
    _, other = login(client, "U1002")
    assert client.delete(f"/v1/me/connections/{row['id']}", headers=other).status_code == 404
    assert client.delete(f"/v1/me/connections/{row['id']}", headers=member).status_code == 200
    assert rpc(client, tokens["access_token"], "tools/list").status_code == 401
    assert client.post("/token", data={"grant_type": "refresh_token", "client_id": tokens["client_id"],
                                       "refresh_token": tokens["refresh_token"]}).status_code == 400


def test_a_refresh_token_works_once_and_denial_gives_no_code(client):
    tokens, member = connect(client)
    body = {"grant_type": "refresh_token", "client_id": tokens["client_id"], "refresh_token": tokens["refresh_token"]}
    fresh = client.post("/token", data=body)
    assert fresh.status_code == 200 and rpc(client, fresh.json()["access_token"], "tools/list").status_code == 200
    assert client.post("/token", data=body).status_code == 400
    assert rpc(client, tokens["access_token"], "tools/list").status_code == 401
    request_id, _ = start(client, register(client))
    url = client.post(f"/v1/me/connections/requests/{request_id}", headers=member, json={"approve": False}).json()["redirect_url"]
    assert "error=access_denied" in url and "code=" not in url
    assert client.post(f"/v1/me/connections/requests/{request_id}", headers=member, json={"approve": True}).status_code == 404


def test_erasing_the_account_ends_the_connections_and_reads_are_audited(client):
    tokens, member = connect(client, "U1002")
    call(client, tokens["access_token"], "list_recent_orders", {})
    export = client.get("/v1/me/data", headers=member).json()
    assert "mcp_read" in str(export) and "Test outside app" in str(export)
    assert client.delete("/v1/me/history", headers=member).status_code == 200
    assert rpc(client, tokens["access_token"], "tools/list").status_code == 401


def test_help_documents_are_resources_and_records_are_not(client):
    tokens, _ = connect(client, scope="claims:read")
    listed = rpc(client, tokens["access_token"], "resources/list").json()["result"]["resources"]
    assert listed and all(r["uri"].startswith("sahay://documents/") for r in listed)
    [content] = rpc(client, tokens["access_token"], "resources/read", {"uri": listed[0]["uri"]}).json()["result"]["contents"]
    assert content["text"].startswith("# ") and "Version" in content["text"]
    for uri in ("sahay://documents/../orders", "sahay://documents/none", "sahay://records/U1001", "file:///etc/passwd"):
        assert "error" in rpc(client, tokens["access_token"], "resources/read", {"uri": uri}).json(), uri


def test_a_prompt_needs_the_access_that_it_uses(client):
    tokens, _ = connect(client, scope="claims:read")
    names = {p["name"] for p in rpc(client, tokens["access_token"], "prompts/list").json()["result"]["prompts"]}
    assert names == {"what_happens_with_my_claim"}
    got = rpc(client, tokens["access_token"], "prompts/get", {"name": "what_happens_with_my_claim"}).json()["result"]
    assert "claims" in got["messages"][0]["content"]["text"]
    assert "error" in rpc(client, tokens["access_token"], "prompts/get", {"name": "explain_my_lab_values"}).json()


def test_a_token_issued_for_another_service_is_refused(client, monkeypatch):
    from sahay.mcp_gateway import Provider

    tokens, _ = connect(client)
    real = Provider.load_access_token

    async def elsewhere(self, token):
        found = await real(self, token)
        return found and found.model_copy(update={"resource": "https://elsewhere.example/mcp"})

    monkeypatch.setattr(Provider, "load_access_token", elsewhere)
    assert rpc(client, tokens["access_token"], "tools/list").status_code == 401
