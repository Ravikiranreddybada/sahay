from pathlib import Path


ROOT = Path(__file__).parents[2]


def test_r13_dockerfile_default_is_one_worker() -> None:
    assert "WEB_CONCURRENCY=1" in (ROOT / "backend" / "Dockerfile").read_text()


def test_r13_terraform_sets_one_worker() -> None:
    terraform = (ROOT / "infra" / "terraform" / "services.tf").read_text()
    assert 'name  = "WEB_CONCURRENCY"' in terraform
    assert 'value = "1"' in terraform
