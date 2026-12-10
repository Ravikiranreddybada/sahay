from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_se9_each_error_maps_to_expected_status():
    from sahay.errors import (
        AuthError,
        BudgetError,
        BusyError,
        ConsentError,
        UpstreamError,
        ValidationError,
        install_error_handlers,
    )

    app = FastAPI()
    install_error_handlers(app)
    cases = [(AuthError, 401), (ConsentError, 403), (BusyError, 409), (BudgetError, 429), (UpstreamError, 502), (ValidationError, 422)]
    for error, _status in cases:
        app.add_api_route(f"/{error.__name__}", lambda error=error: (_ for _ in ()).throw(error("safe detail")))
    client = TestClient(app, raise_server_exceptions=False)
    for error, status in cases:
        response = client.get(f"/{error.__name__}")
        assert response.status_code == status


def test_se9_unknown_error_is_500_without_internal_text():
    from sahay.errors import install_error_handlers

    app = FastAPI()
    install_error_handlers(app)
    app.add_api_route("/boom", lambda: (_ for _ in ()).throw(RuntimeError("secret database password")))
    response = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert response.status_code == 500
    assert "secret database password" not in response.text
