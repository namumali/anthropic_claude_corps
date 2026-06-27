"""Central configuration for Story Bank Builder.

Loads secrets and tunables from the environment (via a local ``.env`` during
development) using ``pydantic-settings``. The Anthropic API key is held as a
``SecretStr`` so it is never printed or logged accidentally — see PRD §12.

Usage::

    from src.story_bank.config import settings
    print(settings)            # API key shown as '**********'
    settings.require_api_key() # raises if the key is missing
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Repo root = three levels up from this file (src/story_bank/config.py).
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Thresholds(BaseSettings):
    """Eval gates from PRD §9.2. A build is release-ready only when these pass."""

    pii_recall_min: float = 0.99
    pii_precision_min: float = 0.90
    leakage_max: int = 0
    faithfulness_min: float = 0.98
    quality_min: float = 4.0
    latency_p95_s_max: float = 20.0
    cost_per_story_usd_max: float = 0.05


# Voice presets surfaced in the UI (PRD §8.2 / C2). Free-form voice is also allowed.
VOICE_PRESETS: dict[str, str] = {
    "warm": "warm, hopeful, and human; centers dignity",
    "formal": "formal, precise, and grant-appropriate",
    "hopeful": "uplifting and forward-looking without overstating",
    "plain": "plain, direct, and jargon-free",
}

DEFAULT_READING_LEVEL = "grade 8"


class Settings(BaseSettings):
    """Application settings. Reads from environment / ``.env``."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Secrets ---
    anthropic_api_key: SecretStr = Field(default=SecretStr(""))

    # --- Pinned model versions (PRD §7.3): small/cheap for redaction + verify,
    #     higher-quality for generation. ---
    redaction_model: str = "claude-3-5-haiku-20241022"
    generation_model: str = "claude-3-5-sonnet-20241022"
    faithfulness_model: str = "claude-3-5-haiku-20241022"

    # --- Request behavior ---
    max_tokens: int = 2048
    max_retries: int = 4
    request_timeout_s: float = 60.0

    # --- Generation defaults ---
    default_voice: str = "warm"
    default_reading_level: str = DEFAULT_READING_LEVEL

    # --- Logging (never emit raw text / PII) ---
    log_level: str = "INFO"

    # --- Paths ---
    prompts_dir: Path = PROJECT_ROOT / "prompts"
    eval_dataset_dir: Path = PROJECT_ROOT / "eval" / "dataset"
    eval_reports_dir: Path = PROJECT_ROOT / "eval" / "reports"
    # Pilot metrics log (PII-free). Lives under data/ (gitignored).
    metrics_path: Path = PROJECT_ROOT / "data" / "metrics.jsonl"

    thresholds: Thresholds = Field(default_factory=Thresholds)

    def has_api_key(self) -> bool:
        return bool(self.anthropic_api_key.get_secret_value())

    def require_api_key(self) -> str:
        """Return the raw key, or raise a clear error if it is not configured."""
        key = self.anthropic_api_key.get_secret_value()
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key."
            )
        return key


# Module-level singleton used across the app.
settings = Settings()
