"""The API with made-up outside services, for ``web/e2e-outside``. Never deploy this module.

It plays the hospital (FHIR), Gmail, Slack, Gemini, the e-mail provider and a receiver of webhooks. ``/__outside`` shows
what they really got, and ``/__outside/work`` does at once what the worker does by the clock.
"""

import json
from contextlib import asynccontextmanager

import httpx

from sahay.connections import app_client
from sahay.connections.ai import Http
from sahay.connections.apps import APPS
from sahay.connections.outbound import Outbound, set_outbound
from sahay.store.tenant import every_org
from tests.fhir_server import FhirFake
from tests.test_client_connections import _args
from tests.test_staff_apps import MAIL, Model, Outside

_hospital, _apps = FhirFake(), Outside()
_mails, _hooks = [], []


def _answer(request: httpx.Request) -> httpx.Response:
    host = request.headers["host"]
    if host.startswith("hooks."):
        names = ("webhook-id", "webhook-timestamp", "webhook-signature")
        _hooks.append({"host": host, "body": request.content.decode(), **{n: request.headers[n] for n in names}})
        return httpx.Response(204)
    if host in {"slack.com", "oauth2.googleapis.com"}:
        _apps.scope = " ".join(APPS["slack" if host == "slack.com" else "gmail"].wanted(host != "slack.com"))
        return _apps.oauth(request)
    return _hospital(request)


def _think(request: httpx.Request) -> httpx.Response:
    """A model with four fixed ideas: it looks, it reads what it found, and it prepares a message."""
    body = json.loads(request.content)
    if body.get("toolConfig", {}).get("functionCallingConfig", {}).get("mode") == "ANY":
        tool = body["tools"][0]["functionDeclarations"][0]
        return Model.reply({"functionCall": {"name": tool["name"], "args": _args(tool["parametersJsonSchema"])}})
    last = json.dumps(body["contents"][-1])
    if "What the tools returned" in last:  # it says only what it can read there
        read = {"beds are full": "The beds are full (#ward).", "moves to 4 pm": "The meeting is at 4 pm (thread T1)."}
        return Model.reply({"text": next((said for words, said in read.items() if words in last), "I found nothing.")})
    if "Tell Ravi" in last:
        return Model.reply({"functionCall": {"name": "send_message", "args": MAIL}})
    if "beds" in last:
        return Model.reply({"functionCall": {"name": "slack_search_public", "args": {"keywords": ["beds"]}}})
    return Model.reply({"functionCall": {"name": "search_threads", "args": {"query": "meeting"}}})


def _post(request: httpx.Request) -> httpx.Response:
    letter = json.loads(request.content)
    _mails.append({"to": letter["to"], "subject": letter["subject"], "text": letter["text"]})
    return httpx.Response(200, json={"id": "m1"})


set_outbound(Outbound(lambda host, port: ("93.184.216.34",), httpx.MockTransport(_answer)))
app_client.set_target(lambda app, http: getattr(_apps, app.id))

from sahay.channels.worker import OutboxWorker  # noqa: E402
from sahay.main import app  # noqa: E402
from sahay.tenancy import events, jobs  # noqa: E402

_start = app.router.lifespan_context


@asynccontextmanager
async def _lifespan(started):
    async with _start(started) as state:
        clients = started.state.agent.deps.clients
        clients.http = Http(httpx.AsyncClient(transport=httpx.MockTransport(_think)), clients.http.anthropic)
        started.state.channels.email.http = httpx.AsyncClient(transport=httpx.MockTransport(_post))
        yield state


app.router.lifespan_context = _lifespan


@app.get("/__outside", include_in_schema=False)
async def seen() -> dict:
    return {"mails": _mails, "hooks": _hooks, "sent": _apps.sent}


@app.post("/__outside/work", include_in_schema=False)
async def work(due: bool = False) -> dict:
    deps, email = app.state.agent.deps, app.state.channels.email
    if due:  # as if a whole period went by
        with every_org():
            await deps.sql.execute("domain", "UPDATE schedules SET done_day='2000-01-01'", ())
    await events.run_once(deps, email, app.state.settings)
    await jobs.run_once(deps, email, app.state.settings)
    worker = OutboxWorker(app.state.channels.email.outbox, email.deliver_outbox)
    while await worker.dispatch_once():
        pass
    return await seen()
