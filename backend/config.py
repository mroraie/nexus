"""Load and validate settings from the .env file and environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .errors import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"


@dataclass(frozen=True)
class Settings:
    """Runtime settings for Phase 1."""

    api_key: str
    model: str = "gpt-4o-mini"
    provider: str = "openai"
    base_url: str | None = None
    timeout: float = 60.0
    max_retries: int = 2
    max_input_chars: int = 50_000


def _read_int(name: str, default: int, *, allow_zero: bool = False) -> int:
    """Read an integer environment variable and validate it."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer.") from exc
    if value < 0 or (value == 0 and not allow_zero):
        raise ConfigError(f"{name} must be a positive integer.")
    return value


def load_settings(env_file: Path | None = None) -> Settings:
    """Read .env and return validated settings.

    Variables already present in the environment take precedence over the
    values inside the .env file.
    """
    env_path = env_file or DEFAULT_ENV_FILE
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ConfigError(
            "OPENAI_API_KEY is not set. Copy .env.example to .env and add your API key."
        )

    raw_timeout = os.getenv("OPENAI_TIMEOUT", "").strip()
    try:
        timeout = float(raw_timeout) if raw_timeout else 60.0
    except ValueError as exc:
        raise ConfigError("OPENAI_TIMEOUT must be a number.") from exc
    if timeout <= 0:
        raise ConfigError("OPENAI_TIMEOUT must be greater than zero.")

    return Settings(
        api_key=api_key,
        model=os.getenv("OPENAI_MODEL", "").strip() or "gpt-4o-mini",
        provider=os.getenv("PROVIDER", "").strip() or "openai",
        base_url=os.getenv("OPENAI_BASE_URL", "").strip() or None,
        timeout=timeout,
        max_retries=_read_int("OPENAI_MAX_RETRIES", 2, allow_zero=True),
        max_input_chars=_read_int("MAX_INPUT_CHARS", 50_000),
    )
