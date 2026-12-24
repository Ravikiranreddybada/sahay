"""Many clients at once, one noisy and one with a dead record system. Local PostgreSQL only; about one minute.

    SAHAY_TEST_PG_URL=postgresql://admin:pw@127.0.0.1:5432/postgres python -m loadtest.clients [--redis redis://127.0.0.1:6379/0]

It makes its own database, starts the API with 4 workers and made-up hospitals, sends chat turns at a fixed rate
(open loop, so a slow answer does not slow the next question) and prints one line for each group of clients.
No AI provider is used: the numbers are Sahay's own time plus 80 ms for each made-up hospital request.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import random
import subprocess
import sys
import tempfile
import time
import uuid
from collections import Counter, defaultdict
from urllib.parse import urlsplit, urlunsplit

import httpx

from sahay.tenancy.gate import BUSY

QUESTIONS = ("What medicines am I taking?", "Show my HbA1c over time", "Show my appointments", "What are the visiting hours?")
FACTS = {"What medicines am I taking?": "Plavix", "Show my HbA1c over time": "7.9", "Show my appointments": "Dr Rao"}
URGENT_TEXT = "My father has severe chest pain and cannot breathe"
PORT = 8123
BASE = f"http://127.0.0.1:{PORT}"
NORMAL, NOISY, DEAD, URGENT = "normal clients", "noisy client", "client with a dead system", "emergency message, noisy client"
# name, and turns a second for each group
PHASES = (
    ("normal only", {NORMAL: 10}),
    ("+ one noisy", {NORMAL: 10, NOISY: 40, URGENT: 0.5}),
    ("+ one dead system", {NORMAL: 10, DEAD: 4}),
    ("+ both", {NORMAL: 10, NOISY: 40, DEAD: 4, URGENT: 0.5}),
)


def make_database(admin_url: str) -> tuple[str, str, str]:
    import psycopg

    from sahay.store.migrate import apply_migrations

    parts = urlsplit(admin_url)
    if parts.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("This test makes and deletes databases. Use a PostgreSQL server on this computer.")
    name = f"load_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f"CREATE ROLE {name} LOGIN PASSWORD 'load' NOSUPERUSER NOBYPASSRLS")
        conn.execute(f"CREATE DATABASE {name} OWNER {name}")
    with psycopg.connect(urlunsplit(parts._replace(path=f"/{name}")), autocommit=True) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    url = urlunsplit(parts._replace(netloc=f"{name}:load@{parts.hostname}:{parts.port}", path=f"/{name}"))
    apply_migrations(url)
    return name, url, admin_url


def drop_database(name: str, admin_url: str) -> None:
    import psycopg

    with psycopg.connect(admin_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE {name} WITH (FORCE)")
        conn.execute(f"DROP ROLE {name}")


def settings_for(url: str, redis: str) -> dict[str, str]:
    from cryptography.fernet import Fernet

    from tests.fhir_server import PEM

    return {
        **os.environ, "SAHAY_ENV": "dev", "SAHAY_DEV_LOGIN": "true", "SAHAY_PLATFORM_LIVE": "true", "SAHAY_DATABASE_URL": url,
        "SAHAY_REDIS_URL": redis, "SAHAY_CONNECTION_KEYS": Fernet.generate_key().decode(), "SAHAY_DATA_DIR": tempfile.mkdtemp(prefix="sahay-load-"),
        "SAHAY_RATE_LIMIT_PER_MIN": "100000", "SAHAY_IP_RATE_LIMIT_PER_MIN": "100000", "SAHAY_REMINDER_INTERVAL_S": "0",
        "SAHAY_EXPECTED_REPLICAS": "4", "SAHAY_TEST_FHIR_PEM": PEM, "GEMINI_API_KEY": "", "ANTHROPIC_API_KEY": "", "SAHAY_LLM_MODE": "offline",
    }


def add_clients(env: dict[str, str], count: int) -> list[tuple[str, str]]:
    """The clients, their connections and one patient each, through the same functions the API uses."""
    os.environ.update({k: v for k, v in env.items() if k.startswith("SAHAY_")})
    from sahay.config import get_settings
    from sahay.connections import store
    from sahay.connections.vault import Vault
    from sahay.store.pool import create_pool
    from sahay.store.sql import PostgresSql
    from sahay.store.tenant import org_scope
    from sahay.tenancy import create_org, patients, people
    from tests.fhir_server import CONFIG, PEM

    async def run() -> list[tuple[str, str]]:
        s = get_settings()
        pool = create_pool(s)
        await pool.open(wait=True)
        sql, vault, made = PostgresSql(pool), Vault.from_settings(s), []
        try:
            for i in range(count + 2):
                host = "dead.test" if i == count + 1 else f"h{i}.test"
                args = argparse.Namespace(name=f"Load Hospital {i}", kind="hospital", city="Pune", owner_email=f"o{i}@load.test", owner_name="Own Er")
                org_id, _ = await create_org.create(sql, args, 3600)
                with org_scope(org_id):
                    config = {**CONFIG, "base_url": f"https://{host}/r4"}
                    conn = await store.add(sql, vault, org_id=org_id, actor="load", provider="fhir", config=config, secret=PEM)
                    await store.record_test(sql, conn, "load", "passed", "")
                    await store.switch(sql, conn, "load", True)
                    who = await patients.link(sql, org_id=org_id, actor="load", name="Suresh Iyer", record_ref="p1", system_id=config["base_url"])
                    link = await people.invite(sql, org_id=org_id, actor="load", email=f"p{i}@load.test", name="Suresh Iyer", role="patient",
                                               patient_id=who.patient_id, ttl_s=3600)
                made.append((f"p{i}@load.test", link["token"]))
        finally:
            await pool.close()
        return made

    return asyncio.run(run())


async def join(http: httpx.AsyncClient, email: str, token: str) -> dict[str, str]:
    signed = (await http.post("/v1/auth/dev-staff", json={"email": email})).raise_for_status().json()
    headers = {"Authorization": f"Bearer {signed['token']}"}
    (await http.post("/v1/join", headers=headers, json={"token": token})).raise_for_status()
    return headers


def kind_of(question: str, answer: str) -> str:
    """What the person really got. An answer with status 200 can still say "busy" or "no answer"."""
    if question == URGENT_TEXT:
        return "emergency advice" if "112" in answer else "NO EMERGENCY NUMBER"
    if BUSY in answer or "many requests" in answer:
        return "told to wait"
    if "did not answer" in answer:
        return "told: system does not answer"
    if question in FACTS:
        return "answered" if FACTS[question] in answer else f"OTHER: {answer[:90]}"
    return "answered"


async def phase(http: httpx.AsyncClient, seconds: int, rates: dict[str, float], who: dict[str, list[dict[str, str]]]) -> dict[str, list[tuple[float, str]]]:
    seen: dict[str, list[tuple[float, str]]] = defaultdict(list)

    async def turn(group: str) -> None:
        question = URGENT_TEXT if group == URGENT else random.choice(QUESTIONS)
        began = time.monotonic()
        try:
            r = await http.post("/v1/chat", headers=random.choice(who[group]), json={"message": question, "thread_id": f"l{uuid.uuid4().hex[:12]}"})
            body = r.json() if r.status_code == 200 else {}
            result = str(r.status_code) if r.status_code != 200 else kind_of(question, str(body.get("answer")))
        except httpx.HTTPError as exc:
            result = type(exc).__name__
        seen[group].append((time.monotonic() - began, result))

    async def send(group: str, rate: float, tasks: asyncio.TaskGroup) -> None:
        start = time.monotonic()
        for n in range(int(rate * seconds)):
            await asyncio.sleep(max(0.0, start + n / rate - time.monotonic()))
            tasks.create_task(turn(group))

    async with asyncio.TaskGroup() as tasks:
        for group, rate in rates.items():
            tasks.create_task(send(group, rate, tasks))
    return seen


def line(name: str, group: str, rows: list[tuple[float, str]]) -> str:
    good = sorted(t for t, result in rows if result in {"answered", "emergency advice"} or result.startswith("told: system"))
    at = [f"{good[min(len(good) - 1, int(len(good) * q))] * 1000:.0f} ms" if good else "-" for q in (0.5, 0.95, 0.99)]
    return f"| {name} | {group} | {len(rows)} | {' | '.join(at)} | {', '.join(f'{k} {v}' for k, v in Counter(r for _, r in rows).most_common())} |"


async def measure(made: list[tuple[str, str]], seconds: int) -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=60, limits=httpx.Limits(max_connections=500)) as http:
        for _ in range(150):
            try:
                if (await http.get("/healthz")).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(0.2)
        else:
            raise SystemExit("the API did not start")
        headers = [await join(http, *one) for one in made]
        who = {NORMAL: headers[:-2], NOISY: [headers[-2]], URGENT: [headers[-2]], DEAD: [headers[-1]]}
        await phase(http, 3, {NORMAL: 10}, who)  # warm up, not counted
        print("| Phase | Who | Turns sent | p50 | p95 | p99 | What they got (times leave out 'told to wait') |\n|---|---|---|---|---|---|---|")
        for name, rates in PHASES:
            seen = await phase(http, seconds, rates, who)
            for group in rates:
                print(line(name, group, seen[group]), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--redis", default="")
    parser.add_argument("--clients", type=int, default=20)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seconds", type=int, default=12, help="for each of the four phases")
    args = parser.parse_args()
    from sahay.store import lock

    name, url, admin = make_database(os.environ["SAHAY_TEST_PG_URL"])
    server = None
    try:
        env = settings_for(url, args.redis)
        subprocess.run([sys.executable, "-m", "sahay.store.lock"], env=env, check=True)
        assert asyncio.run(lock.apply_lock(url)) == []
        made = add_clients(env, args.clients)
        with open(os.path.join(env["SAHAY_DATA_DIR"], "api.log"), "wb") as log:
            print(f"API log: {log.name}")
            server = subprocess.Popen([sys.executable, "-m", "uvicorn", "loadtest.clients_app:app", "--port", str(PORT), "--workers", str(args.workers),
                                       "--no-access-log"], env=env, stdout=log, stderr=log)
            asyncio.run(measure(made, args.seconds))
    finally:
        if server is not None:
            server.terminate()
            server.wait(30)
        drop_database(name, admin)


if __name__ == "__main__":
    main()
