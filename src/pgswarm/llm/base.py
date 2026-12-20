"""Provider-independent LLM interface used by all agents."""

from dataclasses import dataclass
from typing import Any, Protocol


class LLMError(RuntimeError):
    """Raised when the model backend fails or returns an unusable response."""


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class LLMResponse:
    content: str
    tool_calls: tuple[ToolCall, ...] = ()


class LLMClient(Protocol):
    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMResponse: ...


class Embedder(Protocol):
    def embed(self, text: str) -> list[float]: ...
