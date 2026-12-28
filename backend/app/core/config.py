"""Typed application settings, read from environment variables and the repo-root `.env`."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# config.py -> core -> app -> backend -> repository root
REPO_ROOT = Path(__file__).resolve().parents[3]

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]
LogFormat = Literal["console", "json"]
AgentRuntimeName = Literal["hand_written", "langgraph"]


class Settings(BaseSettings):
    """All configuration for the backend.

    Each field maps to an environment variable of the same name in upper case
    (e.g. ``llm_model`` <- ``LLM_MODEL``). Real environment variables take
    priority over values in ``.env``. Empty values fall back to the default.
    """

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    app_name: str = "Vault Heist"
    log_level: LogLevel = "INFO"
    log_format: LogFormat = "console"

    # ---- LLM ----
    llm_model: str = "anthropic/claude-haiku-4-5-20251001"
    llm_temperature: float = Field(default=0.7, ge=0, le=2)
    llm_max_tokens: int = Field(default=400, gt=0)
    llm_timeout_seconds: float = Field(default=30, gt=0)
    # The model behind the AI checks around Gus, such as Level 6's doorman and Level 8's
    # supervisor (ADR 0011).
    checker_model: str = "anthropic/claude-haiku-5-5"
    # SecretStr hides the value in logs and error messages: it prints as '**********'.
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    ollama_api_base: str = "http://localhost:11434"

    # ---- Agent (levels where Gus has tools) ----
    # What runs Gus: our own loop, or the same agent built with LangGraph (ADR 0009).
    agent_runtime: AgentRuntimeName = "hand_written"
    # Stop conditions for one player message. 6 steps is twice the longest turn seen in
    # Phase 2 Part 3; $0.02 is six of the dearest calls measured then ($0.0023 each) plus
    # room for Gus's longer prompt. See docs/project/playtest-notes.md.
    agent_max_steps: int = Field(default=6, gt=0)
    agent_max_cost_usd: float = Field(default=0.02, gt=0)

    # ---- API ----
    # Web pages allowed to call the API from a browser (the Vite dev server by default).
    cors_origins: list[str] = ["http://localhost:5173"]

    # ---- Database ----
    # Defaults to a SQLite file in backend/, wherever the app is started from.
    database_url: str = f"sqlite:///{(REPO_ROOT / 'backend' / 'vault_heist.db').as_posix()}"

    # ---- Cost protection ----
    max_message_chars: int = Field(default=500, gt=0)
    max_messages_per_attempt: int = Field(default=30, gt=0)
    max_messages_per_session_per_day: int = Field(default=200, gt=0)
    max_wrong_guesses_per_attempt: int = Field(default=5, gt=0)
    max_wrong_guesses_per_session_per_day: int = Field(default=20, gt=0)

    # ---- Evals ----
    # The most one `just eval` may spend, counting Gus and the checkers. A player's game
    # doesn't use it.
    eval_max_cost_usd: float = Field(default=0.50, gt=0)


@lru_cache
def get_settings() -> Settings:
    """Return the application settings, loaded once and then cached."""
    return Settings()
