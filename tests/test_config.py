"""Config loading + secret-safety tests (Phase 0, task 2)."""

from src.story_bank.config import VOICE_PRESETS, Settings, settings


def test_settings_loads():
    assert isinstance(settings, Settings)
    assert settings.redaction_model
    assert settings.generation_model
    assert settings.thresholds.pii_recall_min == 0.99
    assert settings.thresholds.leakage_max == 0


def test_api_key_never_leaks_in_repr():
    s = Settings(anthropic_api_key="super-secret-value")
    # SecretStr masks the value in str/repr and in model_dump.
    assert "super-secret-value" not in str(s)
    assert "super-secret-value" not in repr(s)
    assert s.has_api_key() is True
    assert s.require_api_key() == "super-secret-value"


def test_voice_presets_present():
    assert "warm" in VOICE_PRESETS
    assert settings.default_voice in VOICE_PRESETS
