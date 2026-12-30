import pytest

from policy_assistant.settings import Settings


def test_key_is_hidden_when_settings_are_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "not-a-real-key")
    settings = Settings(_env_file=None)
    assert "not-a-real-key" not in repr(settings)
    assert settings.gemini_api_key.get_secret_value() == "not-a-real-key"


def test_app_starts_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert Settings(_env_file=None).gemini_api_key.get_secret_value() == ""
