import os
import subprocess
import sys

import pytest

from sahay.config import Settings
from sahay.main import check_settings


def test_p0a_empty_env_fails_startup(monkeypatch):
    monkeypatch.delenv("SAHAY_ENV", raising=False)
    monkeypatch.delenv("SAHAY_AUTH_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        check_settings(Settings(_env_file=None))


def test_p0a_dev_env_still_boots():
    check_settings(Settings(_env_file=None, env="dev"))


def test_p0a_dev_login_route_absent_in_prod():
    script = "from sahay.main import app; print(any(r.path == '/v1/auth/dev-login' for r in app.routes))"
    for env_name, expected in [("prod", "False"), ("dev", "True")]:
        env = dict(os.environ, SAHAY_ENV=env_name)
        result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True)
        assert result.stdout.strip() == expected


def test_p0a_default_auth_secret_rejected_in_prod():
    with pytest.raises(RuntimeError, match="SAHAY_AUTH_SECRET"):
        check_settings(Settings(_env_file=None, env="prod"))


def test_p0a_short_auth_secret_rejected():
    with pytest.raises(RuntimeError, match="SAHAY_AUTH_SECRET"):
        check_settings(Settings(_env_file=None, env="prod", auth_secret="short"))
