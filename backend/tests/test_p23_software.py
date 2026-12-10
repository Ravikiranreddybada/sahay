import inspect
from importlib.metadata import version


def test_p23se2_version_matches_pyproject():
    from sahay import main

    source = inspect.getsource(main)
    app = main.app
    assert app.version == version("sahay")
    assert 'version="0.3.0"' not in source


def test_p23se3_meta_hides_dev_login_for_public():
    from fastapi.testclient import TestClient

    from sahay import auth, main
    from sahay.config import get_settings

    settings = get_settings()
    member = auth.issue(settings.auth_secret, "U1001", "member", 60)
    with TestClient(main.app) as client:
        assert client.get("/v1/meta").status_code == 401
        assert client.get("/v1/meta", headers={"Authorization": f"Bearer {member}"}).status_code == 403


def test_p23se5_all_router_models_have_prices():
    from sahay.config import Settings
    from sahay.llm.pricing import model_config

    settings = Settings()
    configured = model_config()
    router_models = {
        settings.model_fast, settings.model_smart, settings.model_fallback,
        settings.gemini_model_fast, settings.gemini_model_smart, settings.gemini_model_fallback,
        settings.local_llm_model, "offline",
    }
    assert router_models <= configured["models"].keys()


def test_p23se5_prices_include_explicit_fallback():
    from sahay.llm.pricing import model_config

    configured = model_config()
    assert configured["default_model"] in configured["models"]
    assert set(configured["models"][configured["default_model"]]) == {"input_usd_per_million", "output_usd_per_million"}


def test_p23se1_cors_origins_read_at_app_build():
    from sahay.config import Settings
    from sahay.main import create_app

    app = create_app(Settings(env="prod", cors_origins="https://one.example"))
    cors = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
    assert cors.kwargs["allow_origins"] == ["https://one.example"]
