import pytest
from pydantic import ValidationError

from pgswarm.config import Settings


def test_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.chat_model == "qwen3:latest"
    assert settings.llm_backend == "ollama"


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PGSWARM_CHAT_MODEL", "qwen3:4b")
    assert Settings(_env_file=None).chat_model == "qwen3:4b"


def test_step_limit_is_validated() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, max_agent_steps=0)
