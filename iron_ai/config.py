"""Application-wide configuration and constants for Iron AI."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM providers
    provider: str = "claude"
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"
    gemini_model: str = ""
    openai_model: str = ""
    ollama_model: str = ""
    ollama_host: str = "http://localhost:11434"

    # How hard the model thinks on chat turns: off | low | medium | high.
    thinking_effort: Literal["off", "low", "medium", "high"] = Field(
        "medium", validation_alias=AliasChoices("thinking_effort", "claude_thinking_effort")
    )

    # JSON overrides keyed by default, provider, or provider/model label.
    chat_limits: dict[str, dict[str, int | float]] = {}

    @field_validator("chat_limits")
    @classmethod
    def _chat_limits_are_valid(cls, value):
        from .budget import normalize_limits

        for layer in value.values():
            normalize_limits(layer)
        return value

    # HEVY (Pro API key from https://hevy.com/settings?developer)
    hevy_api_key: str = ""
    # Optional IANA timezone for converting HEVY UTC timestamps into local workout dates
    # (e.g. "America/Los_Angeles"). Empty uses the host machine's local timezone.
    timezone: str = ""

    # Server
    port: int = 8000
    api_docs: bool = False
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    public_url: str = ""
    app_password: str = ""

    @field_validator("public_url")
    @classmethod
    def _public_url_has_no_trailing_slash(cls, value: str) -> str:
        return value.strip().rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()


# ── Application constants ──────────────────────────────────────────────────────

DEFAULT_MODE: str = "lifting"
VALID_MODES: frozenset[str] = frozenset({"lifting"})
VALID_PROVIDERS: frozenset[str] = frozenset({"claude", "gemini", "ollama", "openai"})

load_dotenv()

DATA_DIR = Path(os.environ.get("IRON_DATA_DIR", Path.home() / ".iron_ai")).expanduser()
UPLOADS_DIR = DATA_DIR / "uploads"
WEB_DIST_DIR = Path(
    os.environ.get("IRON_WEB_DIST", Path(__file__).resolve().parent.parent / "web" / "dist")
).expanduser()
IMAGE_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
}
SUPPORTED_IMAGE_TYPES = frozenset(IMAGE_EXTENSIONS)
MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB
