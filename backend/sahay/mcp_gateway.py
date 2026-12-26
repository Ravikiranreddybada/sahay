"""MCP for outside clients (Claude Desktop and others), read-only, behind OAuth 2.1 with PKCE.

The five domain servers trust whoever calls them, so they are never exposed. This gateway
offers their read tools only, and takes the account from the access token: no tool argument
can name another user. A person approves each connection in the web app, sees it there and
can remove it. Writes stay in Sahay, where they are confirmed.

Tokens and codes are stored hashed. Every call is rate limited per account and written to
the access audit.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import time
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    IdentityAssertionParams,
    RefreshToken,
    TokenError,
    construct_redirect_uri,
)
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.lowlevel.helper_types import ReadResourceContents
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from mcp.shared.exceptions import MCPError
from mcp.types import (
    INVALID_PARAMS,
    CallToolResult,
    GetPromptResult,
    Prompt,
    PromptMessage,
    Resource,
    TextContent,
    ToolAnnotations,
)
from mcp.types import Tool as MCPTool

from .mcp_servers.hub import MCPHub
from .rag.chunker import Chunk
from .store import access_audit
from .store.sql import SqlBackend

PATH = "/mcp-gateway"
SERVER_LABELS = {
    "orders": "Medicine orders",
    "care_services": "Lab tests and doctor appointments",
    "claims": "Insurance claims",
    "care_journeys": "Vaccination and surgery plans",
    "health_records": "Medicines, lab values and shared family records",
}
SCOPES = [f"{name}:read" for name in SERVER_LABELS]
PATHS = (PATH, "/authorize", "/token", "/register", "/revoke", "/.well-known/oauth-authorization-server",
         f"/.well-known/oauth-protected-resource{PATH}")
REQUEST_TTL_S, CODE_TTL_S, ACCESS_TTL_S, REFRESH_TTL_S = 600, 300, 3600, 30 * 86_400
DOCUMENT_URI = "sahay://documents/"
# Ready questions for the person's own AI app: name -> (title, the access it needs, text). They only read.
PROMPTS = {
    "prepare_for_a_visit": ("Prepare for a doctor visit", "health_records:read",
                            "Read my visit brief, my medicines and my lab trends from Sahay. Make a one-page list for my doctor: my medicines, "
                            "the values that changed with their dates, and the questions I should ask. Use only what Sahay returns. "
                            "Do not diagnose, and do not tell me to start, stop or change a medicine."),
    "explain_my_lab_values": ("Explain my lab values", "health_records:read",
                              "Read my lab trends from Sahay. For each value give the latest number, the unit, the date and the range that Sahay "
                              "shows. Say in simple words what the test measures. Do not say what illness I have. Tell me to ask my doctor."),
    "what_happens_with_my_claim": ("What happens with my claim", "claims:read",
                                   "List my insurance claims from Sahay. For the newest one say its status, what is missing and what I must do next. "
                                   "Use only what Sahay returns."),
}
MAX_CLIENTS = 500  # registration is open, as the protocol expects, so it is bounded


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class Provider:
    """The OAuth authorization server's storage. The SDK checks PKCE, redirect URIs and expiry."""

    def __init__(self, sql: SqlBackend, consent_url: str, resource_url: str) -> None:
        self.sql, self.consent_url, self.resource_url = sql, consent_url, resource_url

    async def _one(self, sql: str, *args: Any) -> dict[str, Any] | None:
        rows = await self.sql.fetch("domain", sql, args)
        return rows[0] if rows else None

    # --- clients
    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        row = await self._one("SELECT info FROM mcp_clients WHERE client_id=?", client_id)
        return OAuthClientInformationFull.model_validate_json(row["info"]) if row else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        count = await self._one("SELECT COUNT(*) AS n FROM mcp_clients")
        if count and count["n"] >= MAX_CLIENTS:  # remove the oldest clients nobody is connected to
            await self.sql.execute(
                "domain", "DELETE FROM mcp_clients WHERE client_id IN (SELECT client_id FROM mcp_clients WHERE client_id NOT IN "
                "(SELECT client_id FROM mcp_tokens) ORDER BY created_at LIMIT 50)")
        await self.sql.execute("domain", "INSERT INTO mcp_clients (client_id, info, created_at) VALUES (?,?,?)",
                               (client_info.client_id, client_info.model_dump_json(), time.time()))

    # --- the consent step
    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        # a client that names no scope gets what it registered for, so the consent screen shows the real list
        params = params.model_copy(update={"scopes": params.scopes or (client.scope or "").split() or SCOPES})
        request_id = secrets.token_urlsafe(24)
        await self.sql.execute("domain", "DELETE FROM mcp_requests WHERE expires_at < ?", (time.time(),))
        await self.sql.execute(
            "domain", "INSERT INTO mcp_requests (request_id, client_id, params, expires_at) VALUES (?,?,?,?)",
            (request_id, client.client_id, params.model_dump_json(), time.time() + REQUEST_TTL_S))
        return construct_redirect_uri(self.consent_url, request=request_id)

    async def request(self, request_id: str) -> tuple[OAuthClientInformationFull, AuthorizationParams] | None:
        row = await self._one("SELECT client_id, params FROM mcp_requests WHERE request_id=? AND expires_at >= ?", request_id, time.time())
        client = await self.get_client(row["client_id"]) if row else None
        return (client, AuthorizationParams.model_validate_json(row["params"])) if row and client else None

    async def decide(self, request_id: str, user_id: str, approve: bool) -> str | None:
        """Where to send the browser next, or None if the request is gone. One decision per request."""
        found = await self.request(request_id)
        if not found or not await self.sql.execute("domain", "DELETE FROM mcp_requests WHERE request_id=?", (request_id,)):
            return None
        client, params = found
        uri = str(params.redirect_uri)
        if not approve:
            return construct_redirect_uri(uri, error="access_denied", state=params.state)
        code = secrets.token_urlsafe(32)
        data = AuthorizationCode(
            code="", scopes=params.scopes or [], expires_at=time.time() + CODE_TTL_S, client_id=str(client.client_id),
            code_challenge=params.code_challenge, redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            resource=params.resource or self.resource_url, subject=user_id)
        await self.sql.execute("domain", "INSERT INTO mcp_codes (code_hash, user_id, data, expires_at) VALUES (?,?,?,?)",
                               (_hash(code), user_id, data.model_dump_json(), data.expires_at))
        return construct_redirect_uri(uri, code=code, state=params.state)

    async def load_authorization_code(self, client: OAuthClientInformationFull, authorization_code: str) -> AuthorizationCode | None:
        row = await self._one("SELECT data FROM mcp_codes WHERE code_hash=?", _hash(authorization_code))
        if not row:
            return None
        found = AuthorizationCode.model_validate({**json.loads(row["data"]), "code": authorization_code})
        return found if found.client_id == client.client_id else None

    # --- tokens
    async def _issue(self, client_id: str, user_id: str, scopes: list[str], grant_id: str) -> OAuthToken:
        access, refresh, now = secrets.token_urlsafe(32), secrets.token_urlsafe(32), time.time()
        await self.sql.transaction("domain", [(
            "INSERT INTO mcp_tokens (token_hash, kind, grant_id, client_id, user_id, scopes, created_at, expires_at) VALUES (?,?,?,?,?,?,?,?)",
            (_hash(token), kind, grant_id, client_id, user_id, " ".join(scopes), now, now + ttl))
            for token, kind, ttl in ((access, "access", ACCESS_TTL_S), (refresh, "refresh", REFRESH_TTL_S))])
        return OAuthToken(access_token=access, token_type="Bearer", expires_in=ACCESS_TTL_S, refresh_token=refresh, scope=" ".join(scopes))

    async def exchange_authorization_code(self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode) -> OAuthToken:
        if not await self.sql.execute("domain", "DELETE FROM mcp_codes WHERE code_hash=?", (_hash(authorization_code.code),)):
            raise TokenError("invalid_grant", "This code has already been used.")
        return await self._issue(str(client.client_id), str(authorization_code.subject), authorization_code.scopes, secrets.token_hex(16))

    async def _token(self, token: str, kind: str) -> dict[str, Any] | None:
        return await self._one("SELECT * FROM mcp_tokens WHERE token_hash=? AND kind=? AND expires_at >= ?", _hash(token), kind, time.time())

    async def load_refresh_token(self, client: OAuthClientInformationFull, refresh_token: str) -> RefreshToken | None:
        row = await self._token(refresh_token, "refresh")
        if not row or row["client_id"] != client.client_id:
            return None
        return RefreshToken(token=refresh_token, client_id=row["client_id"], scopes=row["scopes"].split(),
                            expires_at=int(row["expires_at"]), subject=row["user_id"], resource=self.resource_url)

    async def exchange_refresh_token(self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]) -> OAuthToken:
        row = await self._token(refresh_token.token, "refresh")
        if not row or not await self.sql.execute("domain", "DELETE FROM mcp_tokens WHERE token_hash=?", (row["token_hash"],)):
            raise TokenError("invalid_grant", "This refresh token has already been used.")
        await self.sql.execute("domain", "DELETE FROM mcp_tokens WHERE grant_id=?", (row["grant_id"],))
        return await self._issue(row["client_id"], row["user_id"], scopes or refresh_token.scopes, row["grant_id"])

    async def load_access_token(self, token: str) -> AccessToken | None:
        row = await self._token(token, "access")
        if not row:
            return None
        return AccessToken(token=token, client_id=row["client_id"], scopes=row["scopes"].split(),
                           expires_at=int(row["expires_at"]), subject=row["user_id"], resource=self.resource_url)

    async def exchange_identity_assertion(self, client: OAuthClientInformationFull, params: IdentityAssertionParams) -> OAuthToken:
        raise TokenError("unsupported_grant_type", "Sign in through Sahay instead.")

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        await self.sql.execute("domain", "DELETE FROM mcp_tokens WHERE grant_id IN (SELECT grant_id FROM mcp_tokens WHERE token_hash=?)",
                               (_hash(token.token),))

    # --- the person's view
    async def connections(self, user_id: str) -> list[dict[str, Any]]:
        rows = await self.sql.fetch(
            "domain", "SELECT t.grant_id, t.scopes, t.created_at, t.expires_at, c.info FROM mcp_tokens t JOIN mcp_clients c "
            "ON c.client_id=t.client_id WHERE t.user_id=? AND t.kind='refresh' AND t.expires_at >= ? ORDER BY t.created_at DESC",
            (user_id, time.time()))
        return [{"id": r["grant_id"], "client": json.loads(r["info"]).get("client_name") or "Unnamed client",
                 "scopes": r["scopes"].split(), "last_used_at": r["created_at"], "expires_at": r["expires_at"]} for r in rows]

    async def disconnect(self, user_id: str, grant_id: str) -> int:
        return await self.sql.execute("domain", "DELETE FROM mcp_tokens WHERE grant_id=? AND user_id=?", (grant_id, user_id))


class Gateway(MCPServer):
    """The read tools of the five servers, filtered by the token's scopes."""

    def __init__(self, *, hub: Callable[[], MCPHub], allow: Callable[[str], Awaitable[bool]], base_url: str, provider: Provider,
                 documents: Callable[[], list[Chunk]]) -> None:
        super().__init__(
            "sahay", instructions="Read your own Sahay records. Nothing can be booked, cancelled or changed from here.",
            auth_server_provider=provider,
            auth=AuthSettings(
                issuer_url=base_url, resource_server_url=f"{base_url}{PATH}",
                validate_token_resource=True,  # refuse a token that was issued for another service
                client_registration_options=ClientRegistrationOptions(enabled=True, valid_scopes=SCOPES, default_scopes=SCOPES),
                revocation_options=RevocationOptions(enabled=True)))
        self._hub, self._allow, self._sql, self._documents = hub, allow, provider.sql, documents

    async def _person(self) -> AccessToken:
        """Every read names a person and counts in their limit."""
        token = get_access_token()
        if token is None or not token.subject:
            raise MCPError(INVALID_PARAMS, "Sign in to Sahay first.")
        if not await self._allow(token.subject):
            raise MCPError(INVALID_PARAMS, "Too many requests. Try again in a minute.")
        return token

    # --- the public help documents. A person's records are never a resource: they come from tools, with a scope and an audit row.
    async def list_resources(self) -> list[Resource]:
        titles = {c.doc_id: c.title for c in self._documents()}
        return [Resource(uri=f"{DOCUMENT_URI}{doc_id}", name=doc_id, title=title, mime_type="text/markdown") for doc_id, title in sorted(titles.items())]

    async def read_resource(self, uri: Any, context: Any = None) -> list[ReadResourceContents]:
        await self._person()
        doc_id = str(uri).removeprefix(DOCUMENT_URI)
        chunks = [c for c in self._documents() if c.doc_id == doc_id]
        if not chunks:
            raise MCPError(INVALID_PARAMS, "No such document.")
        text = "\n\n".join([f"# {chunks[0].title}", f"Version {chunks[0].doc_version}, from {chunks[0].effective_date}",
                            *(f"## {c.heading_path}\n{c.text}" for c in chunks)])
        return [ReadResourceContents(content=text, mime_type="text/markdown")]

    async def list_prompts(self) -> list[Prompt]:
        token = get_access_token()
        scopes = set(token.scopes) if token else set()
        return [Prompt(name=name, title=title) for name, (title, scope, _) in PROMPTS.items() if scope in scopes]

    async def get_prompt(self, name: str, arguments: dict[str, Any] | None = None, context: Any = None) -> GetPromptResult:
        await self._person()
        if name not in {p.name for p in await self.list_prompts()}:
            raise MCPError(INVALID_PARAMS, "No such prompt, or this connection was not given the access it needs.")
        title, _, text = PROMPTS[name]
        return GetPromptResult(description=title, messages=[PromptMessage(role="user", content=TextContent(type="text", text=text))])

    async def list_tools(self) -> list[MCPTool]:
        token = get_access_token()
        scopes = set(token.scopes) if token else set()
        return [MCPTool(name=t.name, description=t.description, input_schema=t.input_schema,
                        annotations=ToolAnnotations(read_only_hint=True))
                for t in self._hub().tools.values()
                if not t.writes and t.name != "get_consultation_preview" and f"{t.server}:read" in scopes]

    async def call_tool(self, name: str, arguments: dict[str, Any], context: Any = None) -> CallToolResult:
        token = get_access_token()
        if token is None or not token.subject:
            raise ToolError("Sign in to Sahay first.")
        if name not in {t.name for t in await self.list_tools()}:
            raise ToolError(f"No such tool, or this connection was not given access to it: {name}")
        if not await self._allow(token.subject):
            raise ToolError("Too many requests. Try again in a minute.")
        result = await self._hub().call(name, arguments, user_id=token.subject, thread_id=f"mcp-{token.client_id}")
        await self._sql.execute("domain", access_audit.INSERT, access_audit.event(
            actor=token.subject, subject=token.subject, action="mcp_read", scope=name,
            outcome="failed" if result.error else "allowed", reason=f"mcp:{token.client_id}"))  # the app acts for the person
        if result.error:
            return CallToolResult(content=[TextContent(type="text", text=result.error)], is_error=True)
        return CallToolResult(content=[TextContent(type="text", text=json.dumps(result.result, default=str))],
                              structured_content=result.result)


def build(*, hub: Callable[[], MCPHub], allow: Callable[[str], Awaitable[bool]], sql: SqlBackend, base_url: str,
          web_url: str, documents: Callable[[], list[Chunk]]) -> tuple[Gateway, Provider, Any]:
    """The gateway, its provider and the ASGI app that serves PATHS. Run `gateway.session_manager` while serving."""
    base_url, web_url = base_url.rstrip("/"), web_url.rstrip("/")
    provider = Provider(sql, f"{web_url}/connect", f"{base_url}{PATH}")
    gateway = Gateway(hub=hub, allow=allow, base_url=base_url, provider=provider, documents=documents)
    # Every request needs a bearer token a browser page cannot attach by itself, so the Host check adds nothing here.
    app = gateway.streamable_http_app(streamable_http_path=PATH, stateless_http=True, json_response=True,
                                      transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    return gateway, provider, app
