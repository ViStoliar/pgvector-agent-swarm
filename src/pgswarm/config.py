"""Typed application settings, read from PGSWARM_* environment variables or a .env file."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PGSWARM_", env_file=".env", extra="ignore")

    llm_backend: Literal["ollama", "mock"] = "ollama"
    ollama_url: str = "http://localhost:11434"
    chat_model: str = "qwen3:latest"
    embed_model: str = "nomic-embed-text"
    embed_dim: int = 768
    llm_timeout: float = 300.0
    verifier_think: bool = True  # Qwen3 thinking mode for the verifier only (slower)
    database_url: str = "postgresql://pgswarm:pgswarm@localhost:5433/pgswarm"
    sandbox_database_url: str = (
        "postgresql://pgswarm_sandbox:pgswarm_sandbox@localhost:5433/pgswarm"
    )
    api_key: str | None = None  # protects POST /api/runs when set
    max_agent_steps: int = Field(default=8, ge=1, le=30)


@lru_cache
def get_settings() -> Settings:
    return Settings()
