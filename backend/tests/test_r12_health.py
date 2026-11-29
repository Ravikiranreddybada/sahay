from pathlib import Path
from types import SimpleNamespace

import pytest

from sahay.main import healthz, readyz


class BrokenRedis:
    async def ping(self):
        raise ConnectionError("unavailable")


@pytest.mark.asyncio
async def test_r12_healthz_makes_no_dependency_calls():
    assert await healthz() == {"status": "ok"}


@pytest.mark.asyncio
async def test_r12_readyz_fails_when_dependency_down():
    agent = SimpleNamespace(deps=SimpleNamespace(index=SimpleNamespace(chunks=[1]), hub=SimpleNamespace(tools={"x": 1})), redis=BrokenRedis())
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(agent=agent, settings=SimpleNamespace(redis_url="redis://down", database_url=None))))
    assert (await readyz(request)).status_code == 503


def test_r12_container_liveness_and_keepalive_configuration():
    root = Path(__file__).resolve().parents[2]
    services = (root / "infra/terraform/services.tf").read_text()
    api = services.split('resource "aws_ecs_task_definition" "api"', 1)[1].split('resource "aws_ecs_service" "api"', 1)[0]
    check = next(line for line in api.splitlines() if "healthCheck" in line)
    assert "/healthz" in check and "/readyz" not in check
    dockerfile = (root / "backend/Dockerfile").read_text()
    assert "--timeout-keep-alive 130" in dockerfile
