from sahay.config import Settings


def test_m7_fast_and_smart_models_differ_or_flagged_single_tier() -> None:
    settings = Settings()
    assert settings.gemini_model_fast != settings.gemini_model_smart or settings.gemini_single_tier


def test_m7_meta_reports_tier_map() -> None:
    settings = Settings()
    assert settings.model_tier_map("gemini") == {
        "fast": settings.gemini_model_fast,
        "smart": settings.gemini_model_smart,
        "single_tier": True,
    }
