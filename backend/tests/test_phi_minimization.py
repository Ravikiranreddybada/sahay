from sahay.safety.minimization import minimize_messages


def test_s14_prompt_sent_to_llm_has_no_raw_phone_or_name() -> None:
    messages = [{"role": "user", "content": "Patient name: Asha Sharma, call 9876543210"}]
    safe = minimize_messages(messages, enabled=True)
    assert "9876543210" not in safe[0]["content"]
    assert "Asha Sharma" not in safe[0]["content"]
    assert messages[0]["content"].endswith("9876543210")


def test_s14_minimization_disabled_until_h9_answered() -> None:
    from sahay.config import Settings

    settings = Settings(_env_file=None)
    assert settings.phi_minimization_enabled is False
    raw = [{"role": "user", "content": "call 9876543210"}]
    assert minimize_messages(raw, enabled=settings.phi_minimization_enabled) == raw
